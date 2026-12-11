# Universal LDW HD Remaster — Mandatory Performance and Optimization Standards

The owner's standard, given on 2026-12-11 for every LDW patcher. It is kept word for word.

## Core philosophy

Classic Last Day of Work (LDW) games are lightweight 2D casual games originally designed to run on extremely low-end computers. This includes Virtual Villagers, Virtual Families, Fish Tycoon, Plant Tycoon, and other classic LDW titles.

These games already function properly and efficiently without graphical enhancements.

An HD remaster should improve visual quality WITHOUT unnecessarily degrading performance, responsiveness, stability, or gameplay.

There is absolutely no justification for introducing significant lag into a simple 2D game because its artwork has been upscaled.

Use common sense. Keep the implementation simple. Preserve existing efficient functionality. Do not overengineer.

## 1. Upscale once and permanently cache the results

* Perform expensive upscaling during patch installation, asset preparation, or a dedicated preprocessing stage.
* Save all successfully processed artwork to a persistent disk cache.
* Reuse cached artwork across game launches.
* Never upscale the same unchanged artwork twice unnecessarily.
* Never perform AI upscaling during ordinary gameplay.
* Never regenerate artwork simply because it appears on screen.
* Invalidate cached artwork only when the source artwork, processing algorithm, or relevant settings change.
* Regenerate only affected assets, not the entire collection.

This applies to ALL graphical assets, including backgrounds, sprites, characters, animals, fish, plants, buildings, furniture, clothing, decorations, collectibles, animations, interface elements, portraits, and event illustrations.

If the processed artwork already exists, USE IT.

## 2. Load once and reuse throughout runtime

* Load frequently used artwork during initialization or scene loading.
* Keep loaded graphical resources available for reuse.
* Maintain a straightforward asset cache or extend the original game's existing cache.
* Share identical graphical resources between game objects.
* Do not repeatedly open and read identical files.
* Do not repeatedly decode identical images.
* Do not repeatedly create identical surfaces or textures.
* Do not repeatedly upload identical textures to the GPU where applicable.
* Do not create separate copies of identical artwork for every object displaying it.
* Avoid unloading frequently used assets only to immediately reload them.

An asset displayed 1,000 times should not need to be loaded 1,000 times.

Load each unique asset once per appropriate residency period and reuse it.

## 3. Do not rebuild unchanged graphics every frame

Most graphical elements in classic LDW games are static or change infrequently.

Examples include:

* Island terrain and scenery.
* Houses and rooms.
* Aquarium backgrounds.
* Greenhouse backgrounds.
* Buildings and furniture.
* Decorations.
* Static vegetation.
* Menus and interface elements.
* Inventory graphics.
* Character portraits.
* Family trees.
* Event illustrations.

Cache static graphical layers and reusable composites wherever appropriate.

Do not reconstruct the entire scene simply because one character, fish, or other object has moved.

Use simple dirty flags or existing state-change events to determine when cached content needs updating.

IMPORTANT: Drawing an already-loaded texture or surface every frame is normal when required by the original rendering architecture. Rebuilding, decoding, recoloring, or upscaling that resource every frame is not.

Preserve correct transparency, layering, occlusion, and animation behavior.

## 4. Handle animated sprites efficiently

LDW games primarily use simple 2D sprite-based animations.

* Reuse existing sprite sheets and animation frames.
* Preprocess or cache HD animation frames.
* Select existing animation frames rather than generating new ones.
* Reuse identical sprite components between game objects.
* Do not repeatedly resize sprite components on the CPU.
* Do not recreate graphical resources merely because an object moved.
* Do not allocate new image buffers every time an animation frame changes.
* Preserve the original animation timing.
* Preserve the original logical sprite dimensions and positioning.

Movement should generally involve changing coordinates and selecting existing animation frames, not reconstructing artwork.

## 5. Cache appearance variations

Where games support appearance variations, including skin tones, hairstyles, clothing, age stages, fish species, plant species, and other graphical combinations:

* Preprocess commonly used variations where practical.
* Cache generated variations for subsequent use.
* Share identical components between objects.
* Cache completed composites when beneficial.
* Rebuild appearance-dependent resources only when their relevant attributes change.
* Do not repeatedly perform identical recoloring operations.
* Do not generate every conceivable combination unnecessarily.
* Preserve assigned appearances across game sessions.

For modifications such as the eleven skin tone variants, recoloring must not become a recurring per-frame operation.

Use simple, reliable cache keys based on the actual graphical dependencies.

## 6. Update only when something changes

Do not continuously recalculate or reconstruct unchanged content.

Examples:

* Update numerical displays when their displayed values change.
* Update character portraits when appearance changes.
* Update furniture graphics when furniture changes.
* Update construction graphics when construction progresses.
* Update plant graphics when growth stages change.
* Update fish graphics when relevant appearance or animation states change.
* Update inventory displays when inventory contents change.
* Update family trees when family data changes.
* Recalculate interface layout when window dimensions change.
* Rebuild static backgrounds when their actual contents change.

If the underlying data has not changed, reuse the existing result.

## 7. Keep expensive operations OUT of the rendering loop

Ordinary frame rendering should primarily consist of retrieving existing graphical resources, selecting animation frames, positioning objects, and drawing them.

The following operations must not occur repeatedly during normal rendering:

* AI inference.
* Image upscaling.
* Image decoding.
* Disk reads and writes.
* CPU-based image resampling.
* Pixel-by-pixel image processing.
* Sprite recoloring.
* Unnecessary image compositing.
* Texture creation and destruction.
* Repeated GPU texture uploads.
* Repeated memory allocation and deallocation.
* Large unnecessary memory copies.
* Asset hashing.
* Directory scanning.
* Configuration parsing.
* Repeated library initialization.
* Excessive diagnostic logging.
* Unnecessary graphics synchronization.
* Blocking waits for background processing.

If an operation can be performed once and reused, do so.

## 8. Respect the original rendering engine

Inspect how each original LDW game handles graphics before modifying its rendering behavior.

Preserve and extend existing efficient mechanisms wherever possible.

* If the game already caches artwork, reuse or extend that cache.
* If the game already manages sprite sheets efficiently, preserve that functionality.
* If the game uses software-rendered surfaces, optimize appropriately for that architecture.
* If the game uses hardware-accelerated textures, reuse those textures efficiently.
* If the game already avoids unnecessary redraws, preserve that behavior.
* If an original function already performs its task efficiently, leave it alone.

Do not assume that every LDW game uses exactly the same engine or rendering backend.

Do not introduce an entirely new graphics framework when a straightforward modification to the existing engine would suffice.

Avoid unnecessary dependencies, redundant hooks, excessive abstraction, and complicated rendering pipelines.

These are simple 2D games. Treat them accordingly.

## 9. Be sensible about memory

Higher-resolution artwork naturally consumes more memory.

A 2× upscale produces 4× as many pixels.
A 4× upscale produces 16× as many pixels.
An 8× upscale produces 64× as many pixels.

Therefore:

* Avoid duplicate graphical resources.
* Share immutable artwork.
* Release temporary processing buffers.
* Reuse existing allocations.
* Avoid unnecessary copies between RAM and VRAM.
* Avoid unbounded caches.
* Prevent memory leaks.
* Respect the address-space limitations of older executables.
* Do not preload every possible graphical combination simultaneously.
* Keep frequently used resources resident when practical.
* Use sensible cache eviction without causing constant unloading and reloading.

Persistent disk caching does NOT mean every cached asset must remain loaded in RAM simultaneously.

Balance memory usage and loading performance intelligently.

## 10. Prevent loading stutter

Expensive asset preparation should preferably occur before gameplay begins.

When runtime loading is necessary:

* Preload predictable and frequently used assets.
* Avoid blocking the main game thread with expensive processing.
* Use background loading only where appropriate and supported.
* Prevent duplicate simultaneous requests for the same asset.
* Avoid excessive worker threads.
* Keep graphics resource creation compatible with the original engine's threading requirements.

Do not introduce complicated multithreading systems if simple preprocessing and caching already solve the problem.

A small sprite appearing on screen should not cause the entire game to freeze.

## 11. Avoid unnecessary rendering overhead

Where supported by the original engine:

* Avoid drawing objects that are completely off-screen.
* Avoid unnecessary rendering of fully obscured objects.
* Reuse static graphical layers.
* Minimize redundant texture bindings and graphics state changes.
* Avoid unnecessary intermediate surfaces.
* Avoid redundant fullscreen rendering passes.
* Avoid unnecessary GPU readbacks.
* Avoid repeatedly scaling an already appropriately sized image.
* Batch compatible drawing operations when beneficial.

Do not blindly implement optimization techniques that are incompatible with the original renderer.

Measure their actual benefit.

## 12. Preserve original gameplay behavior

The graphical remaster must not unnecessarily modify or interfere with:

* Game simulation.
* Character and creature AI.
* Movement.
* Animation timing.
* Aging.
* Growth.
* Reproduction.
* Resource consumption.
* Resource generation.
* Economy.
* Research.
* Construction.
* Random events.
* Game speed settings.
* Offline progression.
* Save and load functionality.
* Existing patches and modifications.

Do not increase simulation frequency simply because rendering frequency increases.

Do not tie gameplay progression to graphical frame rate.

A graphical enhancement should remain a graphical enhancement.

## 13. Maintain correct graphical quality

Performance optimization must not unnecessarily sacrifice the intended HD appearance.

Preserve:

* Original artwork proportions.
* Transparency and alpha channels.
* Sprite alignment.
* Animation consistency.
* Logical object dimensions.
* Drawing order.
* Foreground and background layering.
* Interface positioning.
* Original art style.
* Existing appearance modifications.

Do not simply reduce graphical quality to conceal inefficient implementation.

Correct the underlying inefficiency.

## 14. Profile the actual implementation

Establish baseline performance using the original game.

Compare the original and remastered versions under equivalent conditions.

Measure relevant metrics, including:

* Frame rate and frame-time consistency.
* CPU usage.
* GPU usage where applicable.
* RAM usage.
* VRAM usage where applicable.
* Startup and loading times.
* Disk activity.
* Asset cache hits and misses.
* Image processing frequency.
* Texture or surface creation frequency.
* Memory growth during extended gameplay.

Test mature, heavily populated, or otherwise demanding saves rather than only newly started games.

Test multiple LDW games running simultaneously where relevant.

Do not assume performance is acceptable merely because the game launches successfully.

## 15. Audit and FIX existing performance problems

Inspect the current HD remaster implementation.

Identify exact functions, hooks, and code paths responsible for unnecessary repeated work.

Pay particular attention to rendering callbacks, sprite drawing functions, asset loaders, appearance generation, interface rendering, and graphical processing routines.

Determine whether identical artwork is being:

* Read repeatedly.
* Decoded repeatedly.
* Upscaled repeatedly.
* Recolored repeatedly.
* Composited repeatedly.
* Allocated repeatedly.
* Uploaded repeatedly.
* Destroyed and recreated repeatedly.

For each identified problem:

1. Determine its root cause.
2. Remove unnecessary repeated work.
3. Implement appropriate caching or resource reuse.
4. Verify graphical correctness.
5. Measure the performance improvement.
6. Check for memory leaks and gameplay regressions.

Do not merely recommend optimizations. Implement and verify them.

## 16. Mandatory acceptance criteria

The HD remaster is not complete simply because the artwork looks better.

It must also:

* Remain responsive.
* Maintain smooth gameplay.
* Avoid unnecessary stuttering.
* Avoid redundant computation.
* Avoid unnecessary disk activity.
* Maintain sensible memory usage.
* Preserve original game behavior.
* Remain compatible with existing modifications.
* Remain stable during extended gameplay.

Target original-game performance or better wherever practical, accounting for the unavoidable additional memory and bandwidth requirements of higher-resolution artwork.

Significant avoidable performance regressions are unacceptable.

## FINAL INSTRUCTION

These are classic, lightweight, potato-hardware 2D games.

They do not need an unnecessarily elaborate modern rendering framework to display high-resolution artwork.

Before introducing ANY new operation, ask:

* Has this work already been performed?
* Can the existing result be reused?
* Does this actually need to happen every frame?
* Has anything changed?
* Can this happen during preprocessing instead?
* Does the original engine already handle this efficiently?
* Is there a simpler implementation?

If the artwork already exists, do not regenerate it.
If the artwork is already loaded, do not reload it.
If the appearance has not changed, do not reconstruct it.
If the underlying data has not changed, do not recalculate it.
If the original implementation works efficiently, do not replace it unnecessarily.

PROCESS ONCE. CACHE PERMANENTLY. LOAD ONCE WHEN POSSIBLE. SHARE RESOURCES. REUSE EVERYTHING. UPDATE ONLY WHEN NECESSARY.

The goal is an HD remaster, NOT a performance downgrade.
