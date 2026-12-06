import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { gableRoofTriangles } from './scene-viewer-gable-roof.js';

const canvas = document.querySelector('#viewer');
const messageEl = document.querySelector('#message');
const summary = document.querySelector('#scene-summary');
const roofNote = document.querySelector('#roof-note');
const resetButton = document.querySelector('#reset-view');
const frontButton = document.querySelector('#view-front');
const rearButton = document.querySelector('#view-rear');
const leftButton = document.querySelector('#view-left');
const rightButton = document.querySelector('#view-right');
const localSceneInput = document.querySelector('#scene-json-local');
const viewerParams = new URLSearchParams(location.search);
const comparisonMode = viewerParams.get('mode') === 'photo-comparison';
const structurePreview = comparisonMode && viewerParams.get('structure') === '1';
const roofJunctionPreview = comparisonMode && viewerParams.get('roofJunction') === '1';
const roofJunctions = [];
document.body.classList.toggle('architecture-comparison-embed', comparisonMode);
let comparisonSourceHash = null;
let comparisonReferenceFrame = null;
const comparisonCameras = Object.freeze({
  front: [0, 0, 1], rear: [0, 0, -1], left: [-1, 0, 0], right: [1, 0, 0],
  'left-oblique': [-1, 0.1, -0.5], perspective: [0.9, 0.7, 1.1],
});

function comparisonStatus(report) {
  // Display a falsifiable observation in the iframe and in its same-origin parent.
  if (!comparisonMode) return;
  document.documentElement.dataset.comparisonStatus = report.status;
  if (window.parent !== window) {
    window.parent.postMessage({ type: 'boldungo-architecture-comparison', request: viewerParams.get('request'), ...report }, location.origin);
  }
}
async function sha256(bytes) {
  return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)),
    byte => byte.toString(16).padStart(2, '0')).join('');
}

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x101827);
const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 1000);
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
renderer.outputColorSpace = THREE.SRGBColorSpace;
const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
scene.add(new THREE.HemisphereLight(0xffffff, 0x263247, 2.4));
const light = new THREE.DirectionalLight(0xfff3dd, 2.8);
light.position.set(15, 24, 18);
scene.add(light);
const grid = new THREE.GridHelper(60, 60, 0x53627c, 0x27344b);
scene.add(grid);
const group = new THREE.Group();
group.scale.z = -1;
scene.add(group);

const wallMaterial = new THREE.MeshStandardMaterial({ color: 0xd9d2c3, roughness: 0.65, transparent: true, opacity: 0.88 });
const openingMaterial = new THREE.MeshStandardMaterial({ color: 0x243447, roughness: 0.3 });
const exactRoofMaterial = new THREE.MeshStandardMaterial({ color: 0x5f646b, roughness: 0.65, side: THREE.DoubleSide });
const uncertainRoofMaterial = new THREE.MeshStandardMaterial({ color: 0xd59a55, transparent: true, opacity: 0.32, side: THREE.DoubleSide, depthWrite: false });
const timberMaterial = new THREE.MeshStandardMaterial({ color: 0x9b7045, roughness: 0.72 });
const concreteMaterial = new THREE.MeshStandardMaterial({ color: 0xa9aaa5, roughness: 0.78 });
const genericExteriorMaterial = new THREE.MeshStandardMaterial({ color: 0x8f918d, roughness: 0.74 });
const edgeMaterial = new THREE.LineBasicMaterial({ color: 0x1a202c, transparent: true, opacity: 0.45 });
const observedTerrainMaterial = new THREE.LineDashedMaterial({ color: 0xe4c468, dashSize: 0.28, gapSize: 0.18, transparent: true, opacity: 0.9 });

let currentScene = null;
const terrainNotes = [];

function metric(value) { return Number(value?.value ?? value); }
function knownNumber(value) { return value !== null && value !== undefined && Number.isFinite(Number(value)); }
function addEdges(mesh) { mesh.add(new THREE.LineSegments(new THREE.EdgesGeometry(mesh.geometry), edgeMaterial)); }
function exteriorMaterial(kind) {
  if (kind === 'timber') return timberMaterial;
  if (kind === 'concrete') return concreteMaterial;
  return genericExteriorMaterial;
}

function volumeById(id) { return currentScene?.volumes?.find(item => item.id === id) ?? null; }

function renderVolumes() {
  for (const volume of currentScene.volumes ?? []) {
    const width = metric(volume.width), depth = metric(volume.depth), height = metric(volume.height);
    if (![width, depth, height].every(Number.isFinite)) continue;
    const geometry = new THREE.BoxGeometry(width, height, depth);
    const mesh = new THREE.Mesh(geometry, wallMaterial);
    mesh.userData.architecturalVolumeId = volume.id;
    addEdges(mesh);
    const p = volume.position ?? { x: 0, y: 0, z: 0 };
    mesh.position.set(Number(p.x) + width / 2, Number(p.z) + height / 2, Number(p.y) + depth / 2);
    group.add(mesh);
  }
}

function renderOpenings() {
  for (const opening of currentScene.openings ?? []) {
    const volume = volumeById(opening.volume_id);
    if (!volume) continue;
    const width = metric(volume.width), depth = metric(volume.depth), height = metric(volume.height);
    if (![width, depth, height].every(Number.isFinite)) continue;
    const ow = Number(opening.width), oh = Number(opening.height), ox = Number(opening.offset_horizontal), oz = Number(opening.offset_vertical);
    if (![ow, oh, ox, oz].every(Number.isFinite)) continue;
    const p = volume.position ?? { x: 0, y: 0, z: 0 };
    const thickness = 0.035;
    let geometry, x, y, z;
    if (opening.facade === 'front' || opening.facade === 'rear') {
      geometry = new THREE.BoxGeometry(ow, oh, thickness);
      x = Number(p.x) + ox + ow / 2;
      y = Number(p.z) + oz + oh / 2;
      z = Number(p.y) + (opening.facade === 'front' ? -thickness : depth + thickness);
    } else {
      geometry = new THREE.BoxGeometry(thickness, oh, ow);
      x = Number(p.x) + (opening.facade === 'left' ? -thickness : width + thickness);
      y = Number(p.z) + oz + oh / 2;
      z = Number(p.y) + ox + ow / 2;
    }
    const mesh = new THREE.Mesh(geometry, openingMaterial);
    mesh.position.set(x, y, z);
    group.add(mesh);
  }
}

function renderPlatforms() {
  for (const platform of currentScene.platforms ?? []) {
    const p = platform.position;
    const width = Number(platform.width), depth = Number(platform.depth), thickness = Number(platform.thickness);
    if (!p || ![Number(p.x), Number(p.y), Number(p.z), width, depth, thickness].every(Number.isFinite)) continue;
    const geometry = new THREE.BoxGeometry(width, thickness, depth);
    const mesh = new THREE.Mesh(geometry, exteriorMaterial(platform.material));
    addEdges(mesh);
    // ArchitecturalScene.position.z is the walking surface, not the soffit.
    // Match the stair endpoint and the domain connectivity check.
    mesh.position.set(Number(p.x) + width / 2, Number(p.z) - thickness / 2, Number(p.y) + depth / 2);
    mesh.userData.platformSurface = {id: platform.id, top:mesh.position.y+thickness/2,
      bottom:mesh.position.y-thickness/2};
    mesh.userData.architecturalObjectId = platform.id;
    group.add(mesh);
    // edge_treatment may say that a railing exists, but without explicit edge geometry
    // the preview intentionally does not guess which sides receive posts or rails.
  }
}

function renderPartialWallSegments() {
  for (const wall of currentScene.partial_wall_segments ?? []) {
    const start = wall.start, end = wall.end;
    const height = metric(wall.height);
    if (!start || !end || !knownNumber(height)) continue;
    const values = [start.x, start.y, start.z, end.x, end.y, end.z].map(Number);
    if (!values.every(Number.isFinite)) continue;
    const [sx, sy, sz, ex, ey, ez] = values;
    const vertices = new Float32Array([
      sx, sz, sy,
      ex, ez, ey,
      ex, ez + height, ey,
      sx, sz, sy,
      ex, ez + height, ey,
      sx, sz + height, sy,
    ]);
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', new THREE.BufferAttribute(vertices, 3));
    geometry.computeVertexNormals();
    const base = exteriorMaterial(wall.material);
    const material = base.clone();
    material.side = THREE.DoubleSide;
    const mesh = new THREE.Mesh(geometry, material);
    mesh.userData.architecturalObjectId = wall.id;
    mesh.userData.architecturalThickness = metric(wall.thickness);
    mesh.userData.renderingConvention = 'zero-thickness visible plane when architectural thickness is unknown';
    addEdges(mesh);
    group.add(mesh);
  }
}

function renderStairs() {
  for (const stair of currentScene.stairs ?? []) {
    const start = stair.start, end = stair.end;
    const width = Number(stair.width);
    if (!start || !end || ![Number(start.x), Number(start.y), Number(start.z), Number(end.x), Number(end.y), Number(end.z), width].every(Number.isFinite)) continue;
    const from = new THREE.Vector3(Number(start.x), Number(start.z), Number(start.y));
    const to = new THREE.Vector3(Number(end.x), Number(end.z), Number(end.y));
    const delta = to.clone().sub(from);
    const length = delta.length();
    if (!(length > 0)) continue;
    const thickness = 0.16;
    const geometry = new THREE.BoxGeometry(width, thickness, length);
    const mesh = new THREE.Mesh(geometry, exteriorMaterial(stair.material));
    addEdges(mesh);
    mesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), delta.clone().normalize());
    mesh.position.copy(from).add(to).multiplyScalar(0.5);
    mesh.userData.architecturalObjectId = stair.id;
    group.add(mesh);
  }
}

// Diagnostic sheet only: side is specified by the scene, but height and
// thickness are not known. Never turn this display convention into Scene data.
function renderKnownParapetSides() {
  const built = [];
  const material = new THREE.MeshStandardMaterial({ color:0xb8ab94, side:THREE.DoubleSide,
    transparent:true, opacity:0.72, depthWrite:false, roughness:0.9 });
  for (const stair of currentScene.stairs ?? []) {
    const {start:a,end:b,width} = stair;
    if (!a || !b || ![a.x,a.y,a.z,b.x,b.y,b.z,width].every(Number.isFinite) || width<=0) continue;
    const dx=b.x-a.x,dy=b.y-a.y,len=Math.hypot(dx,dy);
    if (len<=0.01) continue;
    for (const [side,sign] of [['left',1],['right',-1]]) {
      if (stair[side+'_edge'] !== 'solid_parapet') continue;
      const ox=-dy/len*width/2*sign, oy=dx/len*width/2*sign;
      const point=(p,h)=>[p.x+ox,p.z+h,p.y+oy];
      const drawHeight=0.75;
      const geometry=new THREE.BufferGeometry();
      geometry.setAttribute('position',new THREE.Float32BufferAttribute([
        ...point(a,0),...point(b,0),...point(b,drawHeight),
        ...point(a,0),...point(b,drawHeight),...point(a,drawHeight),
      ],3));
      geometry.computeVertexNormals();
      const mesh=new THREE.Mesh(geometry,material);
      mesh.userData.architecturalObjectId=stair.id+':parapet:'+side;
      group.add(mesh);
      built.push(mesh.userData.architecturalObjectId);
    }
  }
  return built;
}

function facadeGroundEndpoints(volume, facade) {
  const width = metric(volume.width), depth = metric(volume.depth);
  if (![width, depth].every(Number.isFinite)) return null;
  const p = volume.position ?? { x: 0, y: 0, z: 0 };
  const x = Number(p.x), y = Number(p.y), z = Number(p.z) + 0.035;
  if (![x, y, z].every(Number.isFinite)) return null;
  if (facade === 'right') return [new THREE.Vector3(x + width + 0.06, z, y), new THREE.Vector3(x + width + 0.06, z, y + depth)];
  if (facade === 'left') return [new THREE.Vector3(x - 0.06, z, y), new THREE.Vector3(x - 0.06, z, y + depth)];
  if (facade === 'front') return [new THREE.Vector3(x, z, y - 0.06), new THREE.Vector3(x + width, z, y - 0.06)];
  if (facade === 'rear') return [new THREE.Vector3(x, z, y + depth + 0.06), new THREE.Vector3(x + width, z, y + depth + 0.06)];
  return null;
}

function renderTerrain() {
  const profiles = currentScene.terrain?.profiles ?? [];
  const host = currentScene.volumes?.[0];
  if (!host) return;
  for (const profile of profiles) {
    const hasMetricProfile = [profile.start_elevation, profile.end_elevation, profile.outward_extent].every(knownNumber);
    if (hasMetricProfile) {
      terrainNotes.push(`Terrain ${profile.facade} : profil métrique disponible ; surface détaillée pas encore rendue dans cet aperçu.`);
      continue;
    }
    const endpoints = facadeGroundEndpoints(host, profile.facade);
    if (!endpoints) continue;
    const geometry = new THREE.BufferGeometry().setFromPoints(endpoints);
    const marker = new THREE.Line(geometry, observedTerrainMaterial);
    marker.computeLineDistances();
    marker.userData.terrainGradeStatus = 'observed-unmetered';
    marker.userData.facade = profile.facade;
    group.add(marker);
    terrainNotes.push(`Terrain ${profile.facade} : pente observée mais non métrée ; le trait pointillé localise seulement la façade concernée, sans inventer d’angle ni d’amplitude.`);
  }
}

function shedRoofPlane(volume, roof, degrees, material) {
  const width = metric(volume.width), depth = metric(volume.depth), height = metric(volume.height);
  if (![width, depth, height, degrees].every(Number.isFinite) || !roof.down_slope_direction) return null;
  const direction = roof.down_slope_direction;
  const alongDepth = direction === 'front' || direction === 'rear';
  const run = alongDepth ? depth : width;
  const cross = alongDepth ? width : depth;
  const rise = Math.tan(THREE.MathUtils.degToRad(degrees)) * run;
  const geometry = new THREE.PlaneGeometry(cross, Math.hypot(run, rise));
  const mesh = new THREE.Mesh(geometry, material);
  const p = volume.position ?? { x: 0, y: 0, z: 0 };
  mesh.rotation.x = -Math.PI / 2;
  if (alongDepth) {
    mesh.rotation.x += (direction === 'rear' ? -1 : 1) * THREE.MathUtils.degToRad(degrees);
    mesh.position.set(Number(p.x) + width / 2, Number(p.z) + height + rise / 2, Number(p.y) + depth / 2);
  } else {
    mesh.rotation.x = -Math.PI / 2;
    mesh.rotation.y = (direction === 'right' ? -1 : 1) * THREE.MathUtils.degToRad(degrees);
    mesh.position.set(Number(p.x) + width / 2, Number(p.z) + height + rise / 2, Number(p.y) + depth / 2);
  }
  return mesh;
}

function gableRoofMesh(volume, roof, material, joinWalls = false) {
  const width = metric(volume.width), depth = metric(volume.depth), height = metric(volume.height);
  const p = volume.position ?? { x: 0, y: 0, z: 0 };
  if (![width, depth, height, Number(p.x), Number(p.y), Number(p.z)].every(Number.isFinite)) return null;
  if (!knownNumber(roof.pitch_degrees) || !roof.ridge_direction) return null;
  const data = gableRoofTriangles({
    x: Number(p.x),
    y: Number(p.y),
    z: Number(p.z),
    width,
    depth,
    height,
    pitchDegrees: Number(roof.pitch_degrees),
    overhang: Number(roof.overhang ?? 0),
    ridgeDirection: roof.ridge_direction,
    joinWalls,
  });
  if (!data) return null;
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(data.vertices), 3));
  geometry.computeVertexNormals();
  const mesh = new THREE.Mesh(geometry, material);
  mesh.userData.architecturalObjectId = roof.id;
  mesh.userData.ridgeDirection = data.ridgeDirection;
  mesh.userData.ridgeElevation = data.ridgeElevation;
  addEdges(mesh);
  if (joinWalls && data.gableVertices.length) {
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position',new THREE.Float32BufferAttribute(data.gableVertices,3));
    geometry.computeVertexNormals();
    const material = wallMaterial.clone();
    material.side = THREE.DoubleSide;
    material.transparent = false;
    const gables = new THREE.Mesh(geometry,material);
    gables.userData.architecturalObjectId = roof.id+':gable-wall-closures';
    mesh.add(gables);
    roofJunctions.push({id:roof.id,wallZ:data.topElevation,ridgeZ:data.ridgeElevation,
      outerEaveZ:data.outerEaveElevation,closedWallFaces:data.gableVertices.length/9});
  }
  return mesh;
}

function renderRoofs(joinWalls = false) {
  const notes = [];
  for (const roof of currentScene.roofs ?? []) {
    if(joinWalls && roof.type !== 'gable') continue;
    const volume = volumeById(roof.volume_id);
    if (!volume) continue;
    if (roof.type === 'flat') {
      const width = metric(volume.width), depth = metric(volume.depth), height = metric(volume.height);
      const geometry = new THREE.PlaneGeometry(width, depth);
      const mesh = new THREE.Mesh(geometry, exactRoofMaterial);
      mesh.rotation.x = -Math.PI / 2;
      const p = volume.position ?? { x: 0, y: 0, z: 0 };
      mesh.position.set(Number(p.x) + width / 2, Number(p.z) + height + 0.02, Number(p.y) + depth / 2);
      group.add(mesh);
      notes.push(`${roof.id} : toit plat.`);
      continue;
    }
    if (roof.type === 'gable') {
      const mesh = gableRoofMesh(volume, roof, exactRoofMaterial, joinWalls);
      if (mesh) {
        group.add(mesh);
        notes.push(`${roof.id} : toit à deux pans, faîtage ${roof.ridge_direction}, pente ${roof.pitch_degrees}°.${joinWalls ? ' Pignons prolongés jusqu’aux pans du modèle ; pente non recalibrée.' : ''}`);
      } else {
        const unknowns = [];
        if (!knownNumber(roof.pitch_degrees)) unknowns.push('pente');
        if (!roof.ridge_direction) unknowns.push('direction de faîtage');
        notes.push(`${roof.id} : ${unknowns.join(' et ') || 'géométrie'} inconnue, aucun toit à deux pans arbitraire n’est dessiné.`);
      }
      continue;
    }
    if (roof.type !== 'shed') {
      notes.push(`${roof.id} : type ${roof.type}, aperçu détaillé pas encore pris en charge.`);
      continue;
    }
    if (knownNumber(roof.pitch_degrees) && roof.down_slope_direction) {
      const mesh = shedRoofPlane(volume, roof, Number(roof.pitch_degrees), exactRoofMaterial);
      if (mesh) group.add(mesh);
      notes.push(`${roof.id} : pente ${roof.pitch_degrees}° vers ${roof.down_slope_direction}.`);
      continue;
    }
    const range = roof.pitch_range_degrees;
    if (range && knownNumber(range.min_degrees) && knownNumber(range.max_degrees) && roof.down_slope_direction) {
      const minMesh = shedRoofPlane(volume, roof, Number(range.min_degrees), uncertainRoofMaterial);
      const maxMesh = shedRoofPlane(volume, roof, Number(range.max_degrees), uncertainRoofMaterial);
      if (minMesh) group.add(minMesh);
      if (maxMesh) group.add(maxMesh);
      notes.push(`${roof.id} : pente encore incertaine entre ${range.min_degrees}° et ${range.max_degrees}, descente vers ${roof.down_slope_direction}. Les deux plans transparents montrent les limites, pas un angle choisi.`);
    } else {
      const unknowns = [];
      if (!knownNumber(roof.pitch_degrees) && !range) unknowns.push('pente');
      if (!roof.down_slope_direction) unknowns.push('direction de descente');
      notes.push(`${roof.id} : ${unknowns.join(' et ') || 'géométrie'} inconnue, aucun plan de toiture arbitraire n’est dessiné.`);
    }
  }
  roofNote.textContent = notes.join(' ') || 'Aucune toiture décrite.';
}

function modelFrame() {
  const box = new THREE.Box3().setFromObject(group);
  if (box.isEmpty()) return null;
  return { size: box.getSize(new THREE.Vector3()), center: box.getCenter(new THREE.Vector3()) };
}
function frame(view = 'perspective') {
  const info = comparisonReferenceFrame ?? modelFrame(); if (!info) return;
  const d = Math.max(info.size.x, info.size.y, info.size.z, 1) * 1.9;
  const direction = new THREE.Vector3(...comparisonCameras[view]);
  controls.target.copy(info.center);
  camera.position.copy(info.center).addScaledVector(direction.normalize(), d);
  camera.lookAt(info.center); controls.update();
}

function updateSummary() {
  const roof = currentScene.roofs?.[0];
  const roofLabel = knownNumber(roof?.pitch_degrees) ? `${roof.type} · ${roof.pitch_degrees}°` : roof?.pitch_range_degrees ? `${roof.type} · ${roof.pitch_range_degrees.min_degrees}–${roof.pitch_range_degrees.max_degrees}°` : roof?.type ?? '—';
  const values = [currentScene.name ?? currentScene.id ?? '—', String(currentScene.volumes?.length ?? 0), String(currentScene.openings?.length ?? 0), roofLabel];
  [...summary.querySelectorAll('dd')].forEach((node, index) => { node.textContent = values[index] ?? '—'; });
}

function isArchitecturalScene(candidate) {
  return candidate?.schema_version === '0.2' && Array.isArray(candidate.volumes);
}

async function loadScene() {
  const params = new URLSearchParams(window.location.search);
  const localOnly = params.get('mode') === 'local';
  if (comparisonMode) {
    const sourcePath = params.get('scene'), expected = params.get('sha256');
    if (!sourcePath || !/^[a-f0-9]{64}$/.test(expected ?? '')) {
      throw new Error('Une scène figée et son empreinte sont requises pour la comparaison.');
    }
    const source = new URL(sourcePath, location.href);
    if (source.origin !== location.origin) throw new Error('La scène doit provenir de la même origine.');
    const response = await fetch(source, { mode: 'same-origin' });
    if (!response.ok) throw new Error(`Scène de comparaison indisponible (${response.status}).`);
    const bytes = await response.arrayBuffer();
    comparisonSourceHash = await sha256(bytes);
    if (comparisonSourceHash !== expected) throw new Error('Empreinte de scène inattendue : rendu refusé.');
    const candidate = JSON.parse(new TextDecoder().decode(bytes));
    if (!isArchitecturalScene(candidate)) throw new Error('La scène de comparaison doit être une ArchitecturalScene v0.2.');
    return candidate;
  }
  if (localOnly) {
    try {
      const raw = localStorage.getItem('brickhouse.localArchitecturalScene');
      if (raw) {
        const candidate = JSON.parse(raw);
        if (isArchitecturalScene(candidate)) return candidate;
      }
    } catch { /* show empty local viewer below */ }
    return null;
  }
  const explicitSceneUrl = params.get('scene');
  if (explicitSceneUrl) {
    const response = await fetch(explicitSceneUrl);
    if (!response.ok) throw new Error(`Impossible de charger la Scene explicite (${response.status}).`);
    const value = await response.json();
    const candidate = value?.scene ?? value;
    if (!isArchitecturalScene(candidate)) throw new Error('Le fichier explicite n’est pas une ArchitecturalScene v0.2 valide.');
    return candidate;
  }

  const keys = ['brickhouse.previewArchitecturalScene', 'brickhouse.pendingSceneValidation', 'brickhouse.lastSceneSurveyValidation'];
  for (const key of keys) {
    try {
      const raw = localStorage.getItem(key); if (!raw) continue;
      const value = JSON.parse(raw);
      const candidate = value?.scene ?? value;
      if (isArchitecturalScene(candidate)) return candidate;
    } catch { /* try next source */ }
  }
  return null;
}

try {
  currentScene = await loadScene();
} catch (error) {
  messageEl.textContent = error instanceof Error ? error.message : 'Impossible de charger la Scene explicite.';
}
if (!currentScene) {
  if (!messageEl.textContent) {
    const localOnly = new URLSearchParams(window.location.search).get('mode') === 'local';
    messageEl.textContent = localOnly
      ? 'Mode local : choisissez « Ouvrir un JSON local » pour afficher votre scène. Aucune ancienne référence n’est chargée.'
      : 'Aucune ArchitecturalScene disponible. Revenez au parcours Photos et validez d’abord la reconstruction.';
  }
  comparisonStatus({ status: 'error', detail: messageEl.textContent });
} else {
  const requested = viewerParams.get('view');
  const view = comparisonMode && Object.hasOwn(comparisonCameras, requested) ? requested : 'perspective';
  renderVolumes(); renderOpenings(); renderPlatforms(); renderPartialWallSegments(); renderStairs(); renderTerrain(); renderRoofs();
  if (structurePreview || roofJunctionPreview) comparisonReferenceFrame = modelFrame();
  if (roofJunctionPreview) {
    // The historic envelope frames both variants, so a change in roof
    // extent cannot shift the camera and masquerade as an improvement.
    for (const mesh of group.children.filter(item =>
      (currentScene.roofs ?? []).some(roof=>roof.id===item.userData.architecturalObjectId && roof.type==='gable'))) {
      group.remove(mesh);
      mesh.traverse(obj => obj.geometry?.dispose());
    }
    // Only the gables are reconstructed; don't duplicate shed/flat meshes.
    renderRoofs(true);
    // Closed gables should not show through the front wall from the rear.
    const closedHosts=new Set(roofJunctions.map(j=>(currentScene.roofs ?? []).find(r=>r.id===j.id)?.volume_id));
    for (const mesh of group.children) {
      if (!mesh.userData.architecturalVolumeId || !closedHosts.has(mesh.userData.architecturalVolumeId)) continue;
      mesh.material=wallMaterial.clone();
      mesh.material.transparent=false;
      mesh.material.opacity=1;
    }
  }
  const displayedParapets = structurePreview ? renderKnownParapetSides() : [];
  updateSummary(); frame(view);
  const exteriorCount = (currentScene.platforms?.length ?? 0) + (currentScene.partial_wall_segments?.length ?? 0) + (currentScene.stairs?.length ?? 0);
  const baseMessage = exteriorCount
    ? `Aperçu architectural chargé, avec ${exteriorCount} élément(s) extérieur(s) métriquement défini(s). Les détails non mesurés ne sont pas inventés.`
    : 'Aperçu architectural chargé. Cette vue ne remplace pas la validation nécessaire avant la construction LEGO.';
  messageEl.textContent = [baseMessage, ...terrainNotes, ...(displayedParapets.length ? ['Parapets indicatifs : hauteur d’affichage, non mesurée.'] : [])].join(' ');
  if (comparisonMode) {
    let meshes = 0, triangles = 0;
    const geometryRevision = [];
    group.updateMatrixWorld(true);
    group.traverse(object => {
      if (!object.isMesh) return;
      meshes += 1;
      const geometry = object.geometry, positions = geometry.getAttribute('position');
      triangles += (geometry.index?.count ?? positions.count) / 3;
      geometryRevision.push({
        vertices: Array.from(positions.array), indices: geometry.index ? Array.from(geometry.index.array) : null,
        world: object.matrixWorld.toArray(), // independent of camera or viewport
      });
    });
    const geometrySha256 = await sha256(new TextEncoder().encode(JSON.stringify(geometryRevision)));
    // Report only after actual GPU draw, not just successful JSON decoding.
    resize();
    renderer.render(scene, camera);
    comparisonStatus({
      status: meshes ? 'rendered' : 'error', detail: meshes ? '' : 'Aucun maillage architectural.',
      sceneId: currentScene.id, sceneSha256: comparisonSourceHash, geometrySha256, view, meshes, triangles,
      drawCalls: renderer.info.render.calls,
      cameraPosition: camera.position.toArray(), cameraTarget: controls.target.toArray(),
      sourceNotes: currentScene.notes ?? '', roofNote: roofNote.textContent, terrainNotes, displayedParapets, roofJunctions,
      platformSurfaces:group.children.map(obj=>obj.userData.platformSurface).filter(Boolean),
      // These classes are preserved in Scene v0.2 but not drawn by this viewer.
      omittedClasses: Object.fromEntries(['chimneys', 'equipment', 'visibility', 'relations']
        .map(name => [name, currentScene[name]?.length ?? 0]).filter(([, count]) => count)),
      volumes: (currentScene.volumes ?? []).map(({ id, width, depth, height }) => ({ id, width, depth, height })),
    });
  }
}

resetButton.addEventListener('click', () => frame('perspective'));
frontButton.addEventListener('click', () => frame('front'));
rearButton.addEventListener('click', () => frame('rear'));
leftButton.addEventListener('click', () => frame('left'));
rightButton.addEventListener('click', () => frame('right'));

localSceneInput?.addEventListener('change', async () => {
  const file = localSceneInput.files?.[0];
  if (!file) return;
  try {
    const value = JSON.parse(await file.text());
    const candidate = value?.scene ?? value;
    if (!isArchitecturalScene(candidate)) {
      throw new Error('Ce fichier n’est pas une ArchitecturalScene v0.2 valide.');
    }
    localStorage.setItem('brickhouse.localArchitecturalScene', JSON.stringify(candidate));
    const cleanUrl = new URL(window.location.href);
    cleanUrl.searchParams.delete('scene');
    cleanUrl.searchParams.set('mode', 'local');
    window.location.replace(cleanUrl.toString());
  } catch (error) {
    messageEl.textContent = `Import local impossible : ${error instanceof Error ? error.message : String(error)}`;
    localSceneInput.value = '';
  }
});

function resize() {
  const width = canvas.clientWidth, height = canvas.clientHeight;
  if (canvas.width !== width || canvas.height !== height) {
    renderer.setSize(width, height, false);
    camera.aspect = width / Math.max(height, 1);
    camera.updateProjectionMatrix();
  }
}
function animate() { resize(); controls.update(); renderer.render(scene, camera); requestAnimationFrame(animate); }
animate();
