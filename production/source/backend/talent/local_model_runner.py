"""One-shot offline inference; input/output use pipes, never resume files or logs."""

import json
import resource
import sys
import time


def main():
    import mlx.core as mx
    from mlx_lm import load, stream_generate
    from mlx_lm.sample_utils import make_sampler

    request = json.load(sys.stdin)
    started = time.monotonic()
    model, tokenizer = load(request["model_path"], tokenizer_config={"trust_remote_code": False})
    messages = [
        {
            "role": "system",
            "content": request["instructions"]
            + "\nReturn only a JSON object matching this schema: "
            + json.dumps(request["schema"]),
        },
        {"role": "user", "content": json.dumps(request["input"], ensure_ascii=False)},
    ]
    prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    if len(prompt) > request["max_input_chars"] * 4:
        raise ValueError("Input limit")
    text = ""
    last = None
    for response in stream_generate(
        model,
        tokenizer,
        prompt=prompt,
        max_tokens=request["max_tokens"],
        sampler=make_sampler(temp=0),
    ):
        text += response.text
        last = response
    print(
        json.dumps(
            {
                "text": text,
                "input_tokens": last.prompt_tokens if last else 0,
                "output_tokens": last.generation_tokens if last else 0,
                "metrics": {
                    "elapsed_seconds": round(time.monotonic() - started, 3),
                    "peak_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    "peak_metal_bytes": mx.get_peak_memory(),
                },
            }
        )
    )


if __name__ == "__main__":
    main()
