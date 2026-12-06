export function gableRoofTriangles({
  x,
  y,
  z,
  width,
  depth,
  height,
  pitchDegrees,
  overhang = 0,
  ridgeDirection,
  joinWalls = false,
}) {
  const values = [x, y, z, width, depth, height, pitchDegrees, overhang].map(Number);
  if (!values.every(Number.isFinite)) return null;
  const [px, py, pz, w, d, h, pitch, oh] = values;
  if (!(w > 0) || !(d > 0) || !(h > 0) || !(pitch > 0 && pitch < 90) || oh < 0) return null;
  if (ridgeDirection !== 'depth' && ridgeDirection !== 'width') return null;

  const top = pz + h;
  const x0 = px - oh;
  const x1 = px + w + oh;
  const y0 = py - oh;
  const y1 = py + d + oh;

  let ridgeA;
  let ridgeB;
  let eaveA0;
  let eaveA1;
  let eaveB0;
  let eaveB1;
  let halfRun;

  if (ridgeDirection === 'depth') {
    const ridgeX = px + w / 2;
    halfRun = (w + 2 * oh) / 2;
    ridgeA = [ridgeX, y0];
    ridgeB = [ridgeX, y1];
    eaveA0 = [x0, y0];
    eaveA1 = [x0, y1];
    eaveB0 = [x1, y0];
    eaveB1 = [x1, y1];
  } else {
    const ridgeY = py + d / 2;
    halfRun = (d + 2 * oh) / 2;
    ridgeA = [x0, ridgeY];
    ridgeB = [x1, ridgeY];
    eaveA0 = [x0, y0];
    eaveA1 = [x1, y0];
    eaveB0 = [x0, y1];
    eaveB1 = [x1, y1];
  }

  const tangent = Math.tan((pitch * Math.PI) / 180);
  // In junction mode, mirror backend roof_geometry.py: the support line
  // is on the wall, not at the outside end of the overhang.
  const ridgeZ = top + tangent * (joinWalls ? halfRun - oh : halfRun);
  const eaveZ = joinWalls ? top - tangent * oh : top;
  const v = ([vx, vy], vz) => [vx, vz, vy]; // architectural x/y/z -> THREE x/y/z
  const a0 = v(eaveA0, eaveZ);
  const a1 = v(eaveA1, eaveZ);
  const b0 = v(eaveB0, eaveZ);
  const b1 = v(eaveB1, eaveZ);
  const r0 = v(ridgeA, ridgeZ);
  const r1 = v(ridgeB, ridgeZ);

  const gableVertices = !joinWalls ? [] : ridgeDirection === 'depth'
    ? [...v([px,py],top),...v([px+w,py],top),...v([px+w/2,py],ridgeZ),
       ...v([px+w,py+d],top),...v([px,py+d],top),...v([px+w/2,py+d],ridgeZ)]
    : [...v([px,py+d],top),...v([px,py],top),...v([px,py+d/2],ridgeZ),
       ...v([px+w,py],top),...v([px+w,py+d],top),...v([px+w,py+d/2],ridgeZ)];
  return {
    ridgeDirection,
    topElevation: top,
    ridgeElevation: ridgeZ,
    outerEaveElevation: eaveZ,
    gableVertices,
    vertices: [
      ...a0, ...a1, ...r1,
      ...a0, ...r1, ...r0,
      ...b0, ...r0, ...r1,
      ...b0, ...r1, ...b1,
    ],
  };
}
