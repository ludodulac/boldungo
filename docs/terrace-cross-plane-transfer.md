# Cross-plane transfer diagnostic

Starting report: bede052. Local OpenCV 4.13.0, conversation copies of views 4 and 5, 450x1000. Manual approximate landmarks, not verified against benchmark hashes. No automatic matching claim.

Fit points A=[[80,75],[345,310],[107,128],[169,180]], B=[[207,221],[368,366],[219,252],[255,281]] (roof endpoints and window top corners). Holdout P=[[155,516],[264,513],[286,394]], Q=[[283,555],[379,552],[394,465]] (whole visible passage lintel and separate landing corner). No holdout point used in fit.

Reproduction: numpy least squares on [A,ones(4)] to B for affine; cv2.getPerspectiveTransform(A.astype('float32'),B.astype('float32')) for projective. cv2.perspectiveTransform on P; Euclidean residual against Q.

Affine fit residuals 0.29,0.50,1.85,2.06 px; held-out 146.90,146.34,108.51 px. Projective fit residuals effectively zero; held-out 305.66,322.25,234.94 px. Both rejected for cross-plane transfer. This is a diagnostic of inappropriate planar extrapolation, not a camera pose test: different depth planes, approximate manual points, and roof overhang confound interpretation. Neither transformation establishes 3D positions. Support identity and foot remain unresolved.

Next: use actual perspective camera projection with noncoplanar known anchors, explicit uncertainty, whole-object holdout and fixed-camera candidate comparison. Do not fit unknown camera and unknown geometry from these sparse points alone. No scene changes, no before/after geometry, no general tests run, no merge/deployment.
