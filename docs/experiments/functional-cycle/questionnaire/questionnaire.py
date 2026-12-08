"""Generate and answer a prioritized offline questionnaire. See README.md."""
from argparse import ArgumentParser
from base64 import b64encode
from html import escape
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
import json

from brickhouse.vision.architectural_questions import apply_answers, rank_questions


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def read(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_pairs)


def write(path, text):
    with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as tmp:
        tmp.write(text)
    target = Path(tmp.name)
    try:
        target.replace(path)
    finally:
        target.unlink(missing_ok=True)


def _illustration(region, photos):
    if not region:
        return ""
    view = region["view"]
    x0, y0, x1, y1 = region["bbox"]
    if view not in photos:
        return (
            '<svg class="locator" aria-label="Localisation approximative dans la vue" role="img" '
            'viewBox="0 0 120 90"><rect x="1" y="1" width="118" height="88" fill="#e1ebe7"/>'
            f'<rect x="{120*x0}" y="{90*y0}" width="{120*(x1-x0)}" height="{90*(y1-y0)}" '
            'fill="#9bd6c3" stroke="#085d55" stroke-width="2"/></svg>'
            f'<p class="note">Zone dans la vue {escape(view)} (schéma de localisation)</p>')
    from PIL import Image, ImageOps
    with Image.open(photos[view]) as source:
        im = ImageOps.exif_transpose(source)
        w, h = im.size
        crop = im.crop((int(w*x0), int(h*y0), min(w, max(1, int(w*x1+.99))), min(h, max(1, int(h*y1+.99)))))
        crop.thumbnail((850, 530))
        jpeg = BytesIO()
        crop.convert("RGB").save(jpeg, format="JPEG", quality=86, optimize=True)
    data = b64encode(jpeg.getvalue()).decode("ascii")
    return f'<img alt="Zone examinée dans la vue {escape(view, quote=True)}" src="data:image/jpeg;base64,{data}">'


SCHEMES = {
    "oblique_edge": '<path d="M16 16H100L88 49H16Z"/>',
    "cut_corner": '<path d="M16 16H100V37L88 49H16Z"/>',
    "square_edge": '<path d="M16 16H100V49H16Z"/>',
    "door": '<path d="M33 53V12H81V53M28 53H88M72 34h1"/>',
    "french_window": '<path d="M33 53V12H81V53M28 53H88M42 20h15v32H42zM60 20h13v32H60z"/>',
    "window": '<path d="M33 12H81V38H33Z M24 53H90 M57 13v25"/>',
    "hollow": '<path d="M22 51V17H94V51M15 52H100"/>',
    "solid": '<path d="M22 51V17H94V51Z" fill="#aad8cf"/><path d="M15 52H100"/>',
    "supported": '<path d="M18 45H102M22 43L97 16M28 43V40M54 43V31M77 43V24M96 43V17"/>',
    "floating": '<path d="M18 52H102M22 39L97 12"/>',
    "continuous": '<path d="M17 51H54V37H78V22H102 M17 35H54V21H78V6H102"/>',
    "interrupted": '<path d="M17 51H54V37H78V22H102 M17 35H40M78 6H102"/>',
    "corner_support": '<path d="M16 14H100M88 15V54M88 35L71 15M88 35L98 15"/>',
    "central_support": '<path d="M16 14H100M59 15V54M59 35L40 15M59 35L78 15"/>',
}


def _symbol(name):
    if not isinstance(name, str) or name not in SCHEMES:
        return ""
    return ('<svg class="scheme" aria-hidden="true" viewBox="0 0 115 62" fill="none" '
            'stroke="#09675e" stroke-width="3" stroke-linecap="round" stroke-linejoin="round">'
            + SCHEMES[name] + '</svg>')


def render(result, photos):
    blocks = []
    attrs = lambda s: escape(s, quote=True)
    for idx, q in enumerate(result["questions"], 1):
        q_id = attrs(q["id"])
        choices = [
            '<label><input type="radio" name="' + q_id + '" value="' + attrs(option["id"]) + '">' +
            _symbol(option.get("diagram")) + '<span>' + escape(option["label"]) + '</span></label>'
            for option in q["hypotheses"]]
        choices.append(
            f'<label><input type="radio" name="{q_id}" value="unknown"><span>Je ne sais pas</span></label>')
        blocks.append(
            f'<fieldset><legend>{idx}. {escape(q["label"])}</legend>'
            f'<p><strong>{escape(q["prompt"])}</strong></p>'
            f'{_illustration(q["photo_region"], photos)}<div class="choices">{"".join(choices)}</div></fieldset>')
    body = "".join(blocks) or '<p>Aucune question ne modifierait assez la reconstruction pour être posée.</p>'
    return """<!doctype html>
<html lang="fr"><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; form-action 'none'; base-uri 'none'">
<title>BOLDÜNGO · Vérifier les points incertains</title>
<style>
*{box-sizing:border-box}body{margin:0 auto;max-width:760px;padding:20px;font:1rem/1.5 system-ui,sans-serif;background:#f6faf8;color:#163433}
h1{font-size:clamp(1.6rem,6vw,2.1rem);line-height:1.15}fieldset{min-width:0;margin:20px 0;padding:16px;border:1px solid #8eaca4;border-radius:12px;background:white}
legend{font-weight:750;padding:0 6px}label{min-height:44px;display:flex;align-items:center;gap:12px;margin:6px 0;padding:8px 10px;border:1px solid #b6cbc4;border-radius:8px}
label:has(input:checked){background:#e2f5ee;border-color:#09675e}input{width:20px;height:20px;flex-shrink:0;accent-color:#09675e}
button{min-height:48px;padding:10px 20px;font:inherit;font-weight:bold;background:#08665d;color:white;border:0;border-radius:8px}
img{display:block;max-width:100%;max-height:350px;border-radius:8px}.locator{width:130px}.scheme{width:75px;flex-shrink:0}.note{font-size:.875rem}
</style>
<h1>Vérifier les points incertains</h1>
<p>Réponds uniquement si tu connais la réponse. Les dimensions ne sont pas demandées.</p>
<form id="questions">""" + body + ("""
<button type="submit">Enregistrer les réponses</button><p id="status" role="status"></p>""" if blocks else "") + """
</form>
<p class="note">Ce fichier fonctionne hors ligne. Il contient les extraits affichés, s’il y en a. Garde-le privé.</p>
<script>
document.getElementById('questions').addEventListener('submit', event => {
  event.preventDefault();
  const answers = Object.fromEntries(new FormData(event.currentTarget).entries());
  if (!Object.keys(answers).length) {
    document.getElementById('status').textContent = 'Sélectionne une réponse, ou laisse les questions ouvertes.';
    return;
  }
  const link = document.createElement('a');
  const url = URL.createObjectURL(new Blob([JSON.stringify(answers, null, 2)], {type:'application/json'}));
  link.href = url; link.download = 'boldungo-reponses.json'; link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  document.getElementById('status').textContent = 'Réponses enregistrées dans le fichier téléchargé.';
});
</script></html>
"""


def main():
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    plan = commands.add_parser("plan")
    apply = commands.add_parser("apply")
    for cmd in (plan, apply):
        cmd.add_argument("--hypotheses", type=Path, required=True)
        cmd.add_argument("--state", type=Path, required=True)
        cmd.add_argument("--output", type=Path, required=True)
    plan.add_argument("--html", type=Path)
    plan.add_argument("--photos", type=Path, help="Local JSON mapping view aliases to image paths")
    plan.add_argument("--max-questions", type=int, default=3)
    apply.add_argument("--answers", type=Path, required=True)
    args = parser.parse_args()
    sources = [args.state, args.hypotheses]
    destinations = [args.output]
    if args.command == "plan":
        if args.photos:
            sources.append(args.photos)
        if args.html:
            destinations.append(args.html)
    else:
        sources.append(args.answers)
    destinations = [path.resolve() for path in destinations]
    if len(set(destinations)) != len(destinations) or set(destinations).intersection(
        path.resolve() for path in sources
    ):
        parser.error("output paths must not overwrite inputs or each other")
    state, hypotheses = read(args.state), read(args.hypotheses)
    if args.command == "plan":
        result = rank_questions(hypotheses, state, max_questions=args.max_questions)
        if args.html:
            photos = {k: args.photos.parent / v for k, v in read(args.photos).items()} if args.photos else {}
            write(args.html, render(result, photos))
    else:
        result = apply_answers(hypotheses, state, read(args.answers))
    write(args.output, json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
