const buttons = document.querySelector('#view-buttons');
const photo = document.querySelector('#photo');
const photoCaption = document.querySelector('#photo-caption');
const frame = document.querySelector('#scene-view');
const status = document.querySelector('#comparison-status');
const evidence = document.querySelector('#evidence');

const hashPattern = /^[a-f0-9]{64}$/;
const presets = new Set(['front', 'right', 'left', 'left-oblique', 'rear', 'perspective']);
const axisLabels = { width: 'largeur', depth: 'profondeur', height: 'hauteur' };
const omittedLabels = { chimneys: 'cheminées', equipment: 'équipements', visibility: 'zones de visibilité', relations: 'relations topologiques' };
function localUrl(path, base) {
  if (typeof path !== 'string' || !path.trim()) throw new Error('Une référence locale est manquante.');
  const url = new URL(path, base);
  if (url.origin !== location.origin) throw new Error('Seules les sources de la même origine sont acceptées.');
  return url;
}
async function read(url) {
  const response = await fetch(url, { mode: 'same-origin' });
  if (!response.ok) throw new Error(`Source indisponible (${response.status}).`);
  return response;
}
async function sha256(bytes) {
  return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)),
    byte => byte.toString(16).padStart(2, '0')).join('');
}
function addEvidence(key, value) {
  const label = document.createElement('dt'), content = document.createElement('dd');
  label.textContent = key;
  content.textContent = value;
  evidence.append(label, content);
}
function formatNumber(number, precision = 2) {
  return new Intl.NumberFormat('fr', { maximumFractionDigits: precision }).format(number);
}
function describe(config, report, selection) {
  evidence.replaceChildren();
  addEvidence('Original comparé', `Photo ${selection.photo_index} · SHA-256 ${selection.photo.sha256}`);
  addEvidence('Identité du modèle', `${report.sceneId} · SHA-256 ${report.sceneSha256}`);
  addEvidence('Empreinte de la géométrie dessinée', report.geometrySha256);
  addEvidence('Mesuré dans le rendu', `${report.meshes} maillages · ${report.triangles} triangles · ${report.drawCalls} appels de dessin. Ces nombres ne mesurent pas la fidélité.`);
  addEvidence('Caméra indicative', `${report.view} · non calibrée ; aucun écart pixel à pixel n’est calculé.`);
  for (const volume of report.volumes) {
    for (const [axis, label] of Object.entries(axisLabels)) {
      const field = volume[axis];
      if (!Number.isFinite(field?.value)) {
        addEvidence(`${volume.id} · ${label}`, 'Inconnue ou non fournie.');
        continue;
      }
      const source = field.source?.kind ?? 'source non précisée';
      const confidence = Number.isFinite(field.source?.confidence)
        ? ` · confiance déclarée par la scène : ${formatNumber(100 * field.source.confidence, 1)} %` : '';
      const reference = (config.reference_measurements ?? []).find(r => r.volume_id === volume.id && r.axis === axis);
      const comparison = reference && Number.isFinite(reference.metres) && reference.metres > 0
        ? ` ; référence externe ${formatNumber(reference.metres)} m (${reference.label ?? 'hors photos'}), écart absolu ${formatNumber(Math.abs(field.value - reference.metres))} m (${formatNumber(100 * Math.abs(field.value / reference.metres - 1), 1)} %). L’échelle de la scène n’a pas été modifiée.` : '';
      addEvidence(`${volume.id} · ${label}`, `${formatNumber(field.value, 4)} m (${source}${confidence})${comparison}`);
    }
  }
  addEvidence('Toiture selon la scène', report.roofNote);
  if (report.terrainNotes.length) addEvidence('Terrain', report.terrainNotes.join(' '));
  const omitted = Object.entries(report.omittedClasses).map(([key, count]) => `${omittedLabels[key] ?? key} : ${count}`);
  if (omitted.length) addEvidence('Éléments conservés dans le JSON, non dessinés', omitted.join(' · '));
  if (report.sourceNotes) addEvidence('Notes d’origine et inconnues non résolues', report.sourceNotes);
}

async function start() {
  const params = new URLSearchParams(location.search);
  const configUrl = localUrl(params.get('manifest') ?? './benchmarks/real-house-5/architecture-photo-comparison.json', location.href);
  const config = await (await read(configUrl)).json();
  if (config?.schema_version !== 'boldungo-photo-comparison-0.1' || !hashPattern.test(config.scene?.sha256 ?? '')
      || !Array.isArray(config.views) || config.views.length !== 5) throw new Error('Le manifeste de comparaison doit figer une scène et cinq vues.');
  const manifestUrl = localUrl(config.photo_manifest, configUrl);
  const manifest = await (await read(manifestUrl)).json();
  if (!Array.isArray(manifest.photos) || manifest.photos.length !== 5) throw new Error('Cinq photos originales sont requises.');
  const photoByIndex = new Map(manifest.photos.map(row => [row.photo_index, row]));
  if (photoByIndex.size !== 5 || new Set(config.views.map(view => view.photo_index)).size !== 5) throw new Error('Chaque photo doit être appariée une seule fois.');
  const rows = config.views.map(view => {
    const row = photoByIndex.get(view.photo_index);
    if (!row || !hashPattern.test(row.sha256 ?? '') || !presets.has(view.preset)) throw new Error('Une orientation ou une empreinte photo est absente.');
    return { ...view, photo: row, imageUrl: localUrl(row.path, manifestUrl) };
  });
  const sceneUrl = localUrl(config.scene.path, configUrl);
  let generation = 0, selected = null, objectUrl = null, timer = null;
  const controls = [];

  addEventListener('message', event => {
    if (event.origin !== location.origin || event.source !== frame.contentWindow || !selected
        || event.data?.type !== 'boldungo-architecture-comparison'
        || Number(event.data.request) !== generation) return;
    const report = event.data;
    clearTimeout(timer);
    if (report.status !== 'rendered') {
      status.dataset.state = 'error';
      status.textContent = report.detail || 'Rendu indisponible.';
      return;
    }
    if (report.sceneSha256 !== config.scene.sha256 || report.view !== selected.preset) {
      status.dataset.state = 'error';
      status.textContent = 'Le rendu ne correspond pas à la scène et à la caméra demandées.';
      return;
    }
    status.dataset.state = 'rendered';
    status.dataset.scene = report.sceneSha256;
    status.dataset.view = report.view;
    status.textContent = `Photo ${selected.photo_index} vérifiée · même scène 3D · caméra indicative.`;
    describe(config, report, selected);
  });

  async function select(view) {
    const request = ++generation;
    selected = null;
    clearTimeout(timer);
    status.dataset.state = 'loading';
    status.textContent = 'Vérification de la photo originale et de la scène…';
    photo.hidden = true;
    frame.removeAttribute('src');
    evidence.replaceChildren();
    controls.forEach(([row, button]) => button.setAttribute('aria-pressed', String(row === view)));
    try {
      const response = await read(view.imageUrl);
      const bytes = await response.arrayBuffer();
      const actual = await sha256(bytes);
      if (request !== generation) return;
      if (actual !== view.photo.sha256) throw new Error('Empreinte de photo inattendue : comparaison refusée.');
      if (objectUrl) URL.revokeObjectURL(objectUrl);
      objectUrl = URL.createObjectURL(new Blob([bytes], { type: 'image/jpeg' }));
      photo.src = objectUrl;
      photo.alt = view.photo.label || `Photo originale ${view.photo_index}`;
      photo.hidden = false;
      photoCaption.textContent = `${photo.alt} · indice d’orientation : ${view.label}`;
      const target = new URL('./scene-viewer.html', location.href);
      target.search = new URLSearchParams({
        mode: 'photo-comparison', scene: sceneUrl.href, sha256: config.scene.sha256, view: view.preset, request,
      });
      if (params.get('roofJunction') === '1') target.searchParams.set('roofJunction','1');
      selected = view;
      timer = setTimeout(() => {
        if (request !== generation || status.dataset.state !== 'loading') return;
        status.dataset.state = 'error';
        status.textContent = 'Rendu indisponible : vérifie que WebGL et les dépendances du visualiseur sont accessibles.';
      }, 20000);
      frame.src = target.href;
    } catch (error) {
      if (request !== generation) return;
      status.dataset.state = 'error';
      status.textContent = error.message;
    }
  }
  for (const view of rows) {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = `${view.photo_index} · ${view.label}`;
    button.addEventListener('click', () => select(view));
    buttons.append(button);
    controls.push([view, button]);
  }
  await select(rows[0]);
}

start().catch(error => {
  status.dataset.state = 'error';
  status.textContent = error.message;
});
