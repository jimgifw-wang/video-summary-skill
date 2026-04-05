#!/usr/bin/env python3
"""
用途：使用 WhisperX 將音訊轉成帶時間戳的逐字稿
    - 使用 large-v3 模型
    - 支援多語言（中文 / 英文 / 自動偵測）
    - 支援 Speaker Diarization（分辨說話者）
    - 輸出帶時間戳的 JSON 格式
用法：python3 02_transcribe.py <video_name>
"""

import sys
import json
import os
import whisperx
import torch

def transcribe(video_name: str):
    base_dir = "/Users/jim/Developer/videoSummary"
    tmp_dir = f"{base_dir}/tmp/{video_name}"
    audio_path = f"{tmp_dir}/audio.wav"
    output_path = f"{tmp_dir}/transcript.json"

    if not os.path.exists(audio_path):
        print(f"❌ 找不到音訊檔：{audio_path}")
        sys.exit(1)

    print(f"=== [02] 語音轉文字：{video_name} ===")

    # Apple Silicon 使用 CPU（WhisperX 不支援 MPS）
    device = "cpu"
    compute_type = "int8"  # CPU 模式下使用 int8 加速

    # 載入 Whisper large-v3 模型
    print("載入 Whisper large-v3 模型（首次執行會下載 ~3GB）...")
    model = whisperx.load_model(
        "large-v3",
        device,
        compute_type=compute_type,
        language=None  # None = 自動偵測語言（支援中英混合）
    )

    # 語音辨識
    print("開始轉錄...")
    audio = whisperx.load_audio(audio_path)
    result = model.transcribe(
        audio,
        batch_size=8,
        language=None,  # 自動偵測
    )

    print(f"偵測到語言：{result.get('language', 'unknown')}")

    # Word-level 對齊時間戳
    print("對齊詞語時間戳...")
    model_a, metadata = whisperx.load_align_model(
        language_code=result["language"],
        device=device
    )
    result = whisperx.align(
        result["segments"],
        model_a,
        metadata,
        audio,
        device,
        return_char_alignments=False
    )

    # Speaker Diarization（分辨說話者）
    hf_token = os.environ.get("HF_TOKEN", "")
    if hf_token:
        print("執行 Speaker Diarization...")
        diarize_model = whisperx.DiarizationPipeline(
            use_auth_token=hf_token,
            device=device
        )
        # 自動偵測說話者人數（min=1, max=10）
        diarize_segments = diarize_model(audio, min_speakers=1, max_speakers=10)
        result = whisperx.assign_word_speakers(diarize_segments, result)
        print("✅ Speaker Diarization 完成")
    else:
        print("⚠️  未設定 HF_TOKEN，跳過 Speaker Diarization")
        print("   設定方式：export HF_TOKEN='hf_your_token_here'")

    # 輸出 JSON
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"✅ 逐字稿已儲存：{output_path}")

    # 輸出摘要統計
    segments = result.get("segments", [])
    print(f"   共 {len(segments)} 個語音片段")
    if segments:
        duration = segments[-1].get("end", 0)
        print(f"   影片時長：{duration:.1f} 秒（{duration/60:.1f} 分鐘）")

    return output_path

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法：python3 02_transcribe.py <video_name>")
        sys.exit(1)
    transcribe(sys.argv[1])
