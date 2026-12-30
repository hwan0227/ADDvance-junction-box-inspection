ADDvance Unity mixed-product update
Unity version from original project: 6000.6.7f1

1. Extract ZIP to a NEW folder (do not overwrite the original project).
2. Unity Hub > Add > Add project from disk > select the extracted folder containing Assets, Packages, ProjectSettings.
3. Open with original Unity version; wait for asset import/compilation.
4. Tools > ADDvance > Build Factory Demo. This regenerates the scene and meshes and is required for geometry/noise fixes.
5. Open Tools > ADDvance > Open Factory Demo if necessary, then Play > Game > START.
6. EDGE / VLM / TOP VIEW / NEXT ID controls remain. Both sizes share the same line automatically; no product toggle.
7. If lines remain, try SHADOWS OFF or QUALITY: PERFORMANCE and send a screenshot of the Game tab. Exact original visual artifact was not reproduced here.
8. To test: stop Play, then Tools > ADDvance > Rebuild and Run Full Validation. Check Console results.

Changes: corrected bevel limits, separated belt surface heights at intersections, suppressed thin moving cleats, adjusted camera clipping/AA and shadows. New four/six-slot geometry with eight blue terminals, separate pooled templates, mixed feed, illustrative A/B/C profiles, missing/wrong-color/raised fuses, per-size feed/pass/fail counters, and product IDs in the UI. Existing simulated Edge/VLM routing and pass/fail transport retained. Real YOLO/VLM, hardware, actual product dimensions and ratings are NOT implemented or validated by this patch. The existing saved scene also has runtime fallback to new product models; use the rebuild menu for full geometry changes. Windows Builds folder excluded because it contains the old executable. Unity compilation and visual tests have not been run in this environment.
