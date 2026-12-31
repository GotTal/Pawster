//
//  Hotd0gShim.h
//  hotd0g
//
//  Created by Simon Münch on 7/24/26.
//

/*
     hotd0g - A sandbox escape for iOS 15.0 - 27.3 (RC).
     Copyright (C) 2026 Simon Münch (lostfnm)

     This program is free software: you can redistribute it and/or modify
     it under the terms of the GNU General Public License as published by
     the Free Software Foundation, either version 3 of the License, or
     (at your option) any later version.

     This program is distributed in the hope that it will be useful,
     but WITHOUT ANY WARRANTY; without even the implied warranty of
     MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
     GNU General Public License for more details.

     You should have received a copy of the GNU General Public License
     along with this program.  If not, see <https://www.gnu.org/licenses/>.
*/

#ifndef Hotd0gShim_h
#define Hotd0gShim_h

#import <Foundation/Foundation.h>

void hd_set_logger(void (^log)(NSString *line));

NSDictionary *hd_connect(void);
NSDictionary *hd_grant(NSString *path);         // the bug: resolve a caller bookmark -> scope

NSDictionary *hd_status(NSString *path);
NSDictionary *hd_list(NSString *path);
NSDictionary *hd_read(NSString *path, unsigned long long offset, unsigned long long maxBytes);

NSDictionary *hd_identity(void);

NSDictionary *hd_fid_grant(NSString *path);     // LocalStorage route, fid=<inode>
NSDictionary *hd_photos_grant(NSString *path);  // PhotosFileProvider route, relative traversal

// Pawster's scoped-access entry point. Returns a consumed sandbox-extension
// handle for a reachable mobile path, or a negative error code. The caller
// owns the handle and releases it with pb_hotdog_release.
int64_t pb_hotdog_grant(NSString *path);
void pb_hotdog_release(int64_t handle);
BOOL pb_hotdog_set_carrier_url(NSURL *url);
BOOL pb_hotdog_has_carrier(void);

// Directory listing helpers used by Pawster's PosterBoard container locator.
NSArray<NSString *> *_Nullable pb_hotdog_list_directory(NSString *_Nonnull path);
BOOL pb_hotdog_file_exists(NSString *_Nonnull path);
BOOL pb_hotdog_is_directory(NSString *_Nonnull path);
BOOL pb_hotdog_is_readable(NSString *_Nonnull path);

// Scoped listing primitives: the caller holds one hotd0g grant for the scan
// duration, so every child lookup reuses the same sandbox extension instead of
// acquiring and releasing a handle per directory.
NSArray<NSString *> *_Nullable pb_hotdog_list_directory_scoped(NSString *_Nonnull path);
BOOL pb_hotdog_file_exists_scoped(NSString *_Nonnull path);
BOOL pb_hotdog_is_directory_scoped(NSString *_Nonnull path);
BOOL pb_hotdog_is_readable_scoped(NSString *_Nonnull path);
NSString *_Nullable pb_hotdog_status_text(void);

#endif /* Hotd0gShim_h */
