"""Fuse MLX Qwen2 LoRA deltas into a matching local Ollama GGUF."""

import json
import sys
from pathlib import Path

import gguf
import numpy as np
from safetensors.numpy import load_file


def convert(base: Path, folder: Path, output: Path) -> None:
    config = json.loads((folder / "adapter_config.json").read_text())
    scale = config["lora_parameters"]["scale"]
    tensors = load_file(folder / "adapters.safetensors")
    pairs = {}
    for key, data in tensors.items():
        _, _, layer, _, projection, side = key.split(".")
        part = {
            "q_proj": "attn_q",
            "v_proj": "attn_v",
            "k_proj": "attn_k",
            "down_proj": "ffn_down",
            "up_proj": "ffn_up",
            "gate_proj": "ffn_gate",
            "o_proj": "attn_output",
        }[projection]
        pairs.setdefault(f"blk.{int(layer)}.{part}.weight", {})[side] = data.astype(np.float32)
    reader = gguf.GGUFReader(base)
    if reader.fields["general.architecture"].contents() != "qwen2" or not pairs:
        raise ValueError("Expected Qwen2 with LoRA weights")
    writer = gguf.GGUFWriter(output, "qwen2")
    for name, field in reader.fields.items():
        if name.startswith("GGUF.") or name == "general.architecture":
            continue
        writer.add_key_value(
            name,
            field.contents(),
            field.types[0],
            sub_type=field.types[-1] if len(field.types) > 1 else None,
        )
    for tensor in reader.tensors:
        if tensor.name not in pairs:
            writer.add_tensor(tensor.name, tensor.data, raw_dtype=tensor.tensor_type)
            continue
        pair = pairs.pop(tensor.name)
        original = gguf.quants.dequantize(tensor.data, tensor.tensor_type)
        delta = (pair["lora_a"] @ pair["lora_b"]).T
        if delta.shape != original.shape or not np.isfinite(delta).all():
            raise ValueError(tensor.name)
        writer.add_tensor(tensor.name, (original + scale * delta).astype(np.float16))
    if pairs:
        raise ValueError("Unmatched LoRA tensors")
    writer.write_header_to_file()
    writer.write_kv_data_to_file()
    writer.write_tensors_to_file()
    writer.close()


if __name__ == "__main__":
    from reservation import reserve

    with reserve():
        convert(*map(Path, sys.argv[1:]))
