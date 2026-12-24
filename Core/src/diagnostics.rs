//! Passive, numeric-only connection diagnostics. No credentials or error text.
use std::{
    ffi::c_void,
    future::Future,
    net::Ipv4Addr,
    sync::{Arc, Mutex},
    time::{Duration, Instant},
};

pub type Callback = Option<extern "C" fn(*mut c_void, u64, u32, u32, u32, u32, u32, u64)>;
// Results: started=0, succeeded=1, failed=2, timed_out=3, cancelled=4, interrupted=5.
// Stages: query=0, attempt=1, TCP=2, RSD=3, service_TCP=4, RemoteXPC=5,
// pair_verify=6, tunnel=7, Lockdown_TCP=8, Lockdown_session=9.
struct Attempt {
    number: u32,
    peer: u32,
    mode: u32,
    stage: u32,
    start: Instant,
    phase: Instant,
}
pub struct Diagnostics {
    callback: Callback,
    context: *mut c_void,
    id: u64,
    start: Instant,
    state: Mutex<Option<Attempt>>,
}
// The caller keeps the context alive until the synchronous FFI operation returns.
unsafe impl Send for Diagnostics {}
unsafe impl Sync for Diagnostics {}
impl Diagnostics {
    pub fn new(callback: Callback, context: *mut c_void, id: u64) -> Arc<Self> {
        let value = Arc::new(Self {
            callback,
            context,
            id,
            start: Instant::now(),
            state: Mutex::new(None),
        });
        value.emit(0, 0, 0, 0, 0, 0);
        value
    }
    fn emit(&self, attempt: u32, peer: u32, mode: u32, stage: u32, result: u32, millis: u64) {
        if let Some(callback) = self.callback {
            callback(
                self.context,
                self.id,
                attempt,
                peer,
                mode,
                stage,
                result,
                millis,
            );
        }
    }
    fn phase(&self, stage: u32) {
        let mut state = self.state.lock().unwrap();
        if let Some(a) = state.as_mut() {
            if a.stage != 1 {
                self.emit(a.number, a.peer, a.mode, a.stage, 1, elapsed(a.phase));
            }
            a.stage = stage;
            a.phase = Instant::now();
            self.emit(a.number, a.peer, a.mode, stage, 0, 0);
        }
    }
    fn complete_attempt(&self, result: u32) {
        let mut state = self.state.lock().unwrap();
        if let Some(a) = state.as_mut() {
            if a.stage != 0 {
                if a.stage != 1 {
                    self.emit(a.number, a.peer, a.mode, a.stage, result, elapsed(a.phase));
                }
                self.emit(a.number, a.peer, a.mode, 1, result, elapsed(a.start));
                a.stage = 0;
            }
        }
    }
    pub fn finish(&self, result: u32) {
        self.complete_attempt(result);
        self.emit(0, 0, 0, 0, result, elapsed(self.start));
    }
    fn begin_attempt(&self, peer: Ipv4Addr, mode: u32) {
        let mut state = self.state.lock().unwrap();
        let number = state.as_ref().map_or(1, |a| a.number + 1);
        *state = Some(Attempt {
            number,
            peer: u32::from(peer),
            mode,
            stage: 1,
            start: Instant::now(),
            phase: Instant::now(),
        });
        self.emit(number, u32::from(peer), mode, 1, 0, 0);
    }
    pub async fn track<T, E>(
        self: &Arc<Self>,
        peer: Ipv4Addr,
        mode: u32,
        stage: u32,
        future: impl Future<Output = Result<T, E>>,
    ) -> Result<T, E> {
        self.begin_attempt(peer, mode);
        self.phase(stage);
        let result = future.await;
        self.complete_attempt(if result.is_ok() { 1 } else { 2 });
        result
    }
    pub async fn attempt<T, E, F, Fut>(
        self: &Arc<Self>,
        peer: Ipv4Addr,
        mode: u32,
        budget: Duration,
        operation: F,
    ) -> Result<Result<T, E>, tokio::time::error::Elapsed>
    where
        F: FnOnce(idevice_ffi::tunnel_provider::ConnectionObserver) -> Fut,
        Fut: Future<Output = Result<T, E>>,
    {
        self.begin_attempt(peer, mode);
        let diagnostics = Arc::clone(self);
        let observer =
            Some(Arc::new(move |stage| diagnostics.phase(stage)) as Arc<dyn Fn(u32) + Send + Sync>);
        let result = tokio::time::timeout(budget, operation(observer)).await;
        self.complete_attempt(match &result {
            Ok(Ok(_)) => 1,
            Ok(Err(_)) => 2,
            Err(_) => 3,
        });
        result
    }
}
fn elapsed(start: Instant) -> u64 {
    start.elapsed().as_millis().min(u64::MAX as u128) as u64
}

#[cfg(test)]
mod tests {
    use super::*;
    type Events = Mutex<Vec<(u32, u32, u32)>>;
    extern "C" fn collect(
        ctx: *mut c_void,
        _: u64,
        attempt: u32,
        _: u32,
        _: u32,
        stage: u32,
        result: u32,
        _: u64,
    ) {
        unsafe { &*(ctx as *const Events) }
            .lock()
            .unwrap()
            .push((attempt, stage, result));
    }
    #[tokio::test]
    async fn timeout_names_the_pending_stage_and_preserves_result() {
        let events = Events::default();
        let diag = Diagnostics::new(
            Some(collect),
            (&events as *const Events).cast_mut().cast(),
            1,
        );
        let result = diag
            .attempt(
                Ipv4Addr::new(10, 7, 0, 1),
                1,
                Duration::from_millis(1),
                |observe| async move {
                    observe.unwrap()(5);
                    std::future::pending::<Result<(), ()>>().await
                },
            )
            .await;
        assert!(result.is_err());
        diag.finish(2);
        assert_eq!(
            *events.lock().unwrap(),
            vec![
                (0, 0, 0),
                (1, 1, 0),
                (1, 5, 0),
                (1, 5, 3),
                (1, 1, 3),
                (0, 0, 2)
            ]
        );
    }
    #[tokio::test]
    async fn cancellation_does_not_mark_an_incomplete_phase_successful() {
        let events = Events::default();
        let diag = Diagnostics::new(
            Some(collect),
            (&events as *const Events).cast_mut().cast(),
            2,
        );
        let future = diag.attempt(
            Ipv4Addr::new(10, 7, 0, 1),
            1,
            Duration::from_secs(5),
            |observe| async move {
                let observe = observe.unwrap();
                observe(2);
                observe(3);
                std::future::pending::<Result<(), ()>>().await
            },
        );
        assert!(tokio::time::timeout(Duration::from_millis(1), future)
            .await
            .is_err());
        diag.finish(4);
        assert_eq!(
            *events.lock().unwrap(),
            vec![
                (0, 0, 0),
                (1, 1, 0),
                (1, 2, 0),
                (1, 2, 1),
                (1, 3, 0),
                (1, 3, 4),
                (1, 1, 4),
                (0, 0, 4)
            ]
        );
    }

    #[tokio::test]
    async fn failures_and_retries_keep_separate_results_without_error_text() {
        let events = Events::default();
        let diag = Diagnostics::new(
            Some(collect),
            (&events as *const Events).cast_mut().cast(),
            3,
        );
        let failed = diag
            .attempt(
                Ipv4Addr::new(10, 7, 0, 1),
                1,
                Duration::from_secs(1),
                |observe| async move {
                    observe.unwrap()(6);
                    Err::<(), _>("secret error text must not be logged")
                },
            )
            .await
            .unwrap();
        assert_eq!(failed, Err("secret error text must not be logged"));
        let success = diag
            .track(Ipv4Addr::new(10, 7, 0, 3), 3, 9, async { Ok::<_, ()>(17) })
            .await;
        assert_eq!(success, Ok(17));
        diag.finish(1);
        assert_eq!(
            *events.lock().unwrap(),
            vec![
                (0, 0, 0),
                (1, 1, 0),
                (1, 6, 0),
                (1, 6, 2),
                (1, 1, 2),
                (2, 1, 0),
                (2, 9, 0),
                (2, 9, 1),
                (2, 1, 1),
                (0, 0, 1)
            ]
        );
    }
}
