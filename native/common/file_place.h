/* file_place.h -- the router (save_route.h, short names) for the code the Virtual Families 1 and 2 patchers share word
   for word (vf1stats/family_stats.h, vf1looks/looks_common.h): each game's own copy of this header names its own router,
   so the shared code never does.

       file_place(path, cap)       `path`, a file's one long place, becomes the place it is read and written at now
       file_make_parents(path)     every folder on the way to it, made (a writer's, before its file) */
#pragma once

#include "save_route.h"

#define file_place(path, cap) vf1_route_place(path, cap)
#define file_make_parents(path) vf1_route_make_parents(path)
