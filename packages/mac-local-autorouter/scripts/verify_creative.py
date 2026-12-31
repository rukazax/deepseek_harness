#!/usr/bin/env python3
"""Verify staged creative models against HuggingFace LFS metadata (size + sha256)."""
import json, os, sys, hashlib, urllib.request

STAGE = "/srv/tank/LLM/MacBook-Air-M5-32GB/creative"
FILES = [
    ("Comfy-Org/Z-Image-Turbo", "split_files/diffusion_models/z_image_turbo_int8_convrot.safetensors", "z-image-turbo/z_image_turbo_int8_convrot.safetensors"),
    ("Comfy-Org/Z-Image-Turbo", "split_files/text_encoders/qwen_3_4b_fp8_mixed.safetensors", "z-image-turbo/qwen_3_4b_fp8_mixed.safetensors"),
    ("Comfy-Org/Z-Image-Turbo", "split_files/vae/ae.safetensors", "z-image-turbo/ae.safetensors"),
    ("stabilityai/stable-diffusion-xl-base-1.0", "sd_xl_base_1.0.safetensors", "sdxl-base/sd_xl_base_1.0.safetensors"),
    ("facebook/musicgen-small", "model.safetensors", "musicgen-small/model.safetensors"),
    ("facebook/musicgen-medium", "pytorch_model.bin", "musicgen-medium/pytorch_model.bin"),
    ("Lightricks/LTX-Video", "ltxv-2b-0.9.8-distilled.safetensors", "ltx-video-2b/ltxv-2b-0.9.8-distilled.safetensors"),
    ("Lightricks/LTX-Video", "ltxv-spatial-upscaler-0.9.8.safetensors", "ltx-video-2b/ltxv-spatial-upscaler-0.9.8.safetensors"),
    ("Lightricks/LTX-Video", "ltxv-temporal-upscaler-0.9.8.safetensors", "ltx-video-2b/ltxv-temporal-upscaler-0.9.8.safetensors"),
    ("comfyanonymous/flux_text_encoders", "t5xxl_fp16.safetensors", "t5xxl/t5xxl_fp16.safetensors"),
]

_cache = {}
def tree(repo):
    if repo not in _cache:
        url = f"https://huggingface.co/api/models/{repo}/tree/main?recursive=true"
        with urllib.request.urlopen(url, timeout=30) as r:
            _cache[repo] = {e["path"]: e for e in json.load(r) if e.get("type") == "file"}
    return _cache[repo]

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

manifest = []
ok = 0
for repo, rpath, lpath in FILES:
    try:
        e = tree(repo).get(rpath, {})
    except Exception as ex:
        print("API-ERR", repo, rpath, ex); continue
    exp_size = e.get("size") or (e.get("lfs") or {}).get("size")
    exp_sha = (e.get("lfs") or {}).get("oid")
    full = os.path.join(STAGE, lpath)
    got_size = os.path.getsize(full) if os.path.exists(full) else 0
    status = "MISS"
    got_sha = None
    if got_size == exp_size and exp_size:
        got_sha = sha256(full)
        status = "OK" if (not exp_sha or got_sha == exp_sha) else "SHA-MISMATCH"
        if status == "OK":
            ok += 1
    elif got_size:
        status = f"PART {got_size/1e6:.0f}/{exp_size/1e6:.0f} MB"
    print(f"{status:28} {lpath}")
    manifest.append({"repo": repo, "path": rpath, "local": lpath, "size": exp_size, "sha256": exp_sha, "got_size": got_size, "got_sha256": got_sha, "status": status})

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "MANIFEST.creative.json"), "w") as f:
    json.dump(manifest, f, indent=1)
print(f"\ncomplete: {ok}/{len(FILES)}")
