"""Stitch real app screenshots (docs/images/screens, from apps/web/scripts/capture.mjs) into docs/images/demo.gif.
About 30 s: one job from inbox to evidence check, dry run, approval, live run, client reply, then the board and analytics."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SCREENS = ROOT / "docs" / "images" / "screens"
FRAMES = [("01_inbox", "Jobs ranked by fit; scams and injected posts flagged", 3500),
          ("02_job_detail", "Job spec, risk report, requirement -> evidence matrix", 3000),
          ("03_studio_evidence_hover", "Every claim shows the evidence behind it", 3500),
          ("04_studio_dry_run", "Critic, Compliance and the exact dry-run payload + Connects cost", 3000),
          ("05_streaming_run", "Approve: the paused LangGraph thread resumes, streamed live", 2500),
          ("06_submitted", "Submitted exactly once", 2000),
          ("08_messages", "Client replied: suggested answer waits for approval", 3500),
          ("07_pipeline", "Pipeline board updates from marketplace events", 2500),
          ("09_runs", "Every run is traced", 2000),
          ("10_analytics", "Reply rate, Connects, latency and cost", 2500),
          ("11_settings", "Autonomy, budgets and memory you can delete", 2000)]


def main() -> None:
    imgs, durs = [], []
    try:
        font = ImageFont.truetype("arial.ttf", 22)
    except OSError:
        font = ImageFont.load_default()
    for name, caption, ms in FRAMES:
        p = SCREENS / f"{name}.png"
        if not p.exists():
            continue
        im = Image.open(p).convert("RGB").resize((960, 600))
        d = ImageDraw.Draw(im)
        d.rectangle([0, 556, 960, 600], fill=(20, 54, 93))
        d.text((16, 566), caption, fill=(255, 255, 255), font=font)
        imgs.append(im.quantize(colors=128))
        durs.append(ms)
    out = ROOT / "docs" / "images" / "demo.gif"
    imgs[0].save(out, save_all=True, append_images=imgs[1:], duration=durs, loop=0, optimize=True)
    print(out, len(imgs), "frames", sum(durs) / 1000, "s")


if __name__ == "__main__":
    main()
