"""
噪声增强脚本：对录制的语音数据添加不同信噪比(SNR)的噪声，扩充训练集。
"""
import numpy as np
import wave
import os
import random
from glob import glob


def read_wav(filepath):
    with wave.open(filepath, "rb") as wf:
        params = wf.getparams()
        frames = wf.readframes(params.nframes)
        audio = np.frombuffer(frames, dtype=np.int16).astype(np.float64)
    return audio, params


def write_wav(filepath, audio, params):
    audio = np.clip(audio, -32768, 32767).astype(np.int16)
    with wave.open(filepath, "wb") as wf:
        wf.setparams(params)
        wf.writeframes(audio.tobytes())


def rms(signal):
    return np.sqrt(np.mean(signal ** 2))


def add_noise(clean, noise, snr_db):
    """
    按指定SNR混入噪声。
    clean: 干净语音
    noise: 噪声（若短于clean则循环填充）
    snr_db: 目标信噪比 (dB)
    """
    # 将噪声对齐到clean长度
    if len(noise) < len(clean):
        repeats = len(clean) // len(noise) + 1
        noise = np.tile(noise, repeats)
    noise = noise[:len(clean)]

    # 计算当前SNR并调整噪声幅度
    clean_rms = rms(clean)
    noise_rms = rms(noise)
    if noise_rms < 1e-10:
        return clean

    target_noise_rms = clean_rms / (10 ** (snr_db / 20.0))
    noise = noise * (target_noise_rms / noise_rms)
    return clean + noise


def generate_white_noise(length, sample_rate=16000):
    """生成白噪声"""
    return np.random.randn(length) * 5000


def generate_pink_noise(length, sample_rate=16000):
    """生成粉红噪声（1/f）"""
    freqs = np.fft.rfftfreq(length, d=1.0/sample_rate)
    fft = np.fft.rfft(np.random.randn(length))
    fft = fft / np.sqrt(np.maximum(freqs, 0.01))
    noise = np.fft.irfft(fft, n=length)
    noise = noise / np.max(np.abs(noise)) * 5000
    return noise.astype(np.float64)


def augment_dataset(dataset_dir, output_dir, snr_levels=(0, 5, 10)):
    """
    对 dataset_dir 下的所有wav文件添加噪声增强，输出到 output_dir。
    snr_levels: 信噪比列表 (dB)
    """
    os.makedirs(output_dir, exist_ok=True)
    wav_files = glob(os.path.join(dataset_dir, "**", "*.wav"), recursive=True)
    wav_files = [f for f in wav_files if "augment" not in f]
    noise_types = ["white", "pink"]

    print(f"找到 {len(wav_files)} 个wav文件")
    print(f"SNR等级: {snr_levels} dB")
    total_generated = 0

    for wf_path in wav_files:
        clean, params = read_wav(wf_path)
        length = len(clean)

        for snr in snr_levels:
            for noise_type in noise_types:
                # 生成噪声
                if noise_type == "white":
                    noise = generate_white_noise(length)
                else:
                    noise = generate_pink_noise(length)

                # 混合
                noisy = add_noise(clean, noise, snr)

                # 生成输出路径
                rel_path = os.path.relpath(wf_path, dataset_dir)
                out_name = rel_path.replace(".wav", f"_snr{snr}_{noise_type}.wav")
                out_path = os.path.join(output_dir, out_name)
                os.makedirs(os.path.dirname(out_path), exist_ok=True)

                write_wav(out_path, noisy, params)
                total_generated += 1

    print(f"增强完成，共生成 {total_generated} 个噪声文件 → {output_dir}")


def generate_augmented_data_list(augment_dir, label_map):
    """
    为增强数据生成 WeNet 格式的 data.list
    """
    lines = []
    for action_id, label_text in label_map.items():
        cmd_dir = os.path.join(augment_dir, action_id)
        if not os.path.exists(cmd_dir):
            continue
        for fname in sorted(os.listdir(cmd_dir)):
            if fname.endswith('.wav'):
                wav_path = os.path.abspath(os.path.join(cmd_dir, fname))
                key = f"{action_id}_{fname.replace('.wav','')}"
                lines.append(f'{{"key":"{key}","wav":"{wav_path}","txt":"{label_text}"}}')

    list_path = os.path.join(augment_dir, "data.list")
    with open(list_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"已生成增强数据列表: {list_path} ({len(lines)} 条)")


if __name__ == "__main__":
    from command_mapper import TRAINING_LABELS

    # 对原始数据进行增强
    augment_dataset("dataset", "dataset_augmented", snr_levels=(0, 5, 10))
    # 生成增强后的 data.list
    generate_augmented_data_list("dataset_augmented", TRAINING_LABELS)
