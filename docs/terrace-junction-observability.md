# Terrace junction observability audit

Continuation of 4b5145d. Manual visual audit of conversation copies of views 3–5, resized to 1000 pixels on longest side. Not verified byte-identical to benchmark. No automatic detection claimed.

Concrete landing outer upper corner and passage opening upper left/right corners appear in views 4 and 5. Candidate pixel coordinates (x,y): view 4 (286,394), (155,516), (264,513); view 5 (394,465), (283,555), (379,552). Approximate manual readings, not certified correspondences. Lower corners obscured by pots, plants and shadows; reject rather than infer. Three candidates insufficient for fitting a planar homography with independent holdout. The actual stair parapet-to-landing junction is partly occluded by vegetation in both views; the concrete corner is not a substitute for that junction.

Wood deck central Y support visible in view 3 and partly in view 4. Candidate head and brace junction in view 3 (560,292), (560,331), view 4 approximately (430,557), (430,598). Identity uncertain due to cropping and perspective; no independent support point reserved. View 5 does not provide a usable observation of that support. Do not triangulate or infer dimensions from these candidates.

Decision: no camera fit or scene correction admitted. No before/after geometry generated. Next: automatic line/vertex proposals with occlusion handling and independent anchors on wall, landing and deck planes; require enough verified points for pose fit and held-out evaluation. No tests run; documentation-only commit, no photo uploads, no merge or deployment.
