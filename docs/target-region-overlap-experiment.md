# Target-region overlap experiment

Continuation of autonomous-photo-investigation, no scene mutation.
Local OpenCV 4.13.0, five conversation-uploaded photographs in canonical order (not verified byte-identical to repository originals). Manually drawn approximate building polygons; these still include vegetation and movable objects. SIFT 2500 features, reciprocal Lowe ratio 0.8. Pair counts in lexicographic order: 6,13,6,10,3,7,8,4,10,32.

For pairs with at least 12 matches, randomly split with NumPy default_rng(42), 70% fitting, remaining held out. Fit homography with USAC_MAGSAC, 3px threshold. Pair 1–3 held-out transfer errors in pixels: 236.1,267.8,167.7,81.3. Pair 4–5: 285.4,83.7,77.1,266,34.1,3.1,34.5,34.1,566,0. These are unverified candidate matches, not independently labeled ground truth. Homography is not a camera calibration and multiple planes invalidate a single planar model. Visual inspection of pair 4–5 shows vegetation, ladder and incorrect matches surviving the region filter.

Decision: reject calibration and preserve existing scene. Next experiment should use semantic object identity and corner/line landmarks, distinguish facade planes, and reserve independently verified landmarks before fitting. Do not interpret candidate count as accuracy. No photos uploaded to repository. No test suite executed for this documentation-only change.
