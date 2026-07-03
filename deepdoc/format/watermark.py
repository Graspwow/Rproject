import random
import re
import zlib
from typing import Optional, List, Tuple

# === 零宽字符表 ===
ZW_SPACE = "\u200b"  # bit 0
ZW_NONJOIN = "\u200c"  # bit 1
ZW_JOIN = "\u200d"  # bit separator
WORD_JOINER = "\u2060"  # payload start/end sentinel

BIT0, BIT1, SEP, ST = ZW_SPACE, ZW_NONJOIN, ZW_JOIN, WORD_JOINER


def _to_bits_with_crc(payload: str) -> str:
    data = payload.encode("utf-8")
    crc = zlib.crc32(data).to_bytes(4, "big")
    framed = len(data).to_bytes(4, "big") + data + crc  # [len|data|crc]
    return "".join(f"{byte:08b}" for byte in framed)


def _bits_to_zw(bits: str) -> str:
    return SEP.join(BIT1 if b == "1" else BIT0 for b in bits)


def _zw_to_bits(zw: str) -> str:
    parts = zw.split(SEP)
    bits = []
    for p in parts:
        if p == BIT0:
            bits.append("0")
        elif p == BIT1:
            bits.append("1")
        else:
            pass
    return "".join(bits)


def _from_bits_with_crc(bits: str) -> bytes:
    if len(bits) % 8 != 0:
        raise ValueError("Bit length not multiple of 8.")
    by = bytes(int(bits[i:i + 8], 2) for i in range(0, len(bits), 8))
    if len(by) < 8:
        raise ValueError("Framed data too short.")
    data_len = int.from_bytes(by[0:4], "big")
    body = by[4:4 + data_len]
    if len(body) != data_len or len(by) < 8 + data_len:
        raise ValueError("Length field mismatch.")
    crc_got = int.from_bytes(by[4 + data_len:8 + data_len], "big")
    crc_exp = zlib.crc32(body)
    if crc_got != crc_exp:
        raise ValueError("CRC mismatch.")
    return body


def _all_packet_spans(text: str) -> List[Tuple[int, int]]:
    """找到所有 ST ... ST 的区间（非贪婪）。"""
    spans = []
    i = 0
    while True:
        s = text.find(ST, i)
        if s == -1: break
        e = text.find(ST, s + len(ST))
        if e == -1: break
        spans.append((s, e + len(ST)))
        i = e + len(ST)
    return spans


# ========== 对外 API ==========

def embed_watermark(
        visible_text: str,
        watermark_ascii: str,
        every_n: int = 12,
        copies: "int | str" = 3,
        mode: str = "uniform",
        seed: int = 20250902,
) -> str:
    """
    将 ASCII 水印重复嵌入到可见文本中。
    - visible_text: 原文
    - watermark_ascii: 仅 ASCII（便于跨系统）
    - every_n: 'every' 模式无效；步长插入的基准
    - copies:
        - int: 均匀分布插入该数量的副本
        - "every": 在每个步长位置都插入
    - mode:
        - "uniform": 均匀分布（默认）
        - "random": 随机分布（指定 seed 保复现）
    """
    if not watermark_ascii.isascii():
        raise ValueError("watermark_ascii 需为 ASCII 字符。")

    bits = _to_bits_with_crc(watermark_ascii)
    zw_seq = _bits_to_zw(bits)
    packet = f"{ST}{zw_seq}{ST}"

    if not visible_text:
        # 无可见文本时，直接重复拼接
        if copies == "every":
            return packet
        k = copies if isinstance(copies, int) and copies > 0 else 1
        return packet * k

    # 计算可插入的“槽位”索引：在每个 every_n 后面认为是一个槽位
    slots = list(range(every_n, len(visible_text) + 1, every_n))
    if not slots:
        # 文本很短，则退化为尾部插入
        slots = [len(visible_text)]

    # 决定要用哪些槽位
    chosen = []
    if copies == "every":
        chosen = slots
    else:
        k = copies if isinstance(copies, int) and copies > 0 else 1
        k = min(k, len(slots))
        if mode == "random":
            rnd = random.Random(seed)
            chosen = sorted(rnd.sample(slots, k))
        else:  # uniform
            if k == 1:
                chosen = [slots[len(slots) // 2]]
            else:
                # 在 slots 上等间距选 k 个
                step = (len(slots) - 1) / (k - 1)
                chosen = [slots[round(i * step)] for i in range(k)]
                chosen = sorted(set(chosen))

    # 根据 chosen 在字符序列上插入 packet
    out = []
    slot_idx = 0
    next_slot_pos = chosen[slot_idx] if chosen else None
    for i, ch in enumerate(visible_text, start=1):
        out.append(ch)
        if next_slot_pos is not None and i == next_slot_pos:
            out.append(packet)
            slot_idx += 1
            next_slot_pos = chosen[slot_idx] if slot_idx < len(chosen) else None

    # 兜底：如果还有未插入的（例如 slots 不够），全部追加到末尾
    while slot_idx < len(chosen):
        out.append(packet)
        slot_idx += 1

    return "".join(out)


def extract_watermark(text_with_wm: str) -> Optional[str]:
    """
    抓取全部副本，逐个解码，按多数投票返回最常见的 ASCII 水印。
    """
    # 找所有 ST ... ST 的片段
    pattern = re.escape(ST) + r"(.*?)" + re.escape(ST)
    zw_payloads = re.findall(pattern, text_with_wm, flags=re.DOTALL)

    results = []
    for p in zw_payloads:
        try:
            bits = _zw_to_bits(p)
            data = _from_bits_with_crc(bits)
            s = data.decode("utf-8")
            if s.isascii():
                results.append(s)
        except Exception:
            continue

    if not results:
        return None

    # 多数投票
    from collections import Counter
    counter = Counter(results)
    return counter.most_common(1)[0][0]


def strip_zero_width(text: str) -> str:
    """清除常见的零宽字符。"""
    zw_set = [
        "\u200b", "\u200c", "\u200d", "\u2060",
        "\u180e", "\ufeff", "\u200e", "\u200f",
        "\u202a", "\u202b", "\u202c", "\u202d", "\u202e",
    ]
    return re.sub("|".join(map(re.escape, zw_set)), "", text)


# ========== 演示 ==========
if __name__ == "__main__":
    raw = "人工智能正在改变世界。Welcome to ChainLink! 这是一段用于水印鲁棒性测试的文本。"
    wm = "model=Qwen2.5; run=2025-09-02; owner=ChainLink"

    print("原文:", raw)

    # 方案 A：每个步长处都插入（极强鲁棒）
    wm_every = embed_watermark(raw, wm, every_n=10, copies="every")
    print("副本：水印结果为:", wm_every)
    print("副本=every，长度膨胀系数≈", len(wm_every) / len(raw))

    # 方案 B：均匀分布 5 份
    wm_5 = embed_watermark(raw, wm, every_n=12, copies=5, mode="uniform")
    print("副本：水印结果为:", wm_5)
    print("副本=5，长度膨胀系数≈", len(wm_5) / len(raw))

    # 解码与投票
    print("解出(wm_every):", extract_watermark(wm_every))
    print("解出(wm_5):", extract_watermark(wm_5))

    # 模拟被清洗一部分副本后（简单删除部分 ST 包）
    spans = _all_packet_spans(wm_5)
    damaged = list(wm_5)
    for s, e in spans[::2]:  # 删掉一半的副本
        for j in range(s, e):
            damaged[j] = ""
    damaged = "".join(damaged)
    print("部分受损后仍可解码:", extract_watermark(damaged) is not None)
