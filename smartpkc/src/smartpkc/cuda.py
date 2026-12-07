def require_cuda():
    import torch

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA không khả dụng. Cần PyTorch CUDA để xử lý nhận diện.")
    torch.cuda.init()


def onnx_session(weights, device="cpu"):
    if device == "cuda:0":
        require_cuda()
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    options.log_severity_level = 3
    if device == "cuda:0":
        if "CUDAExecutionProvider" not in ort.get_available_providers():
            raise RuntimeError("Cần ONNX Runtime GPU với CUDAExecutionProvider.")
        options.add_session_config_entry("session.disable_cpu_ep_fallback", "1")
        providers = ["CUDAExecutionProvider"]
    else:
        providers = ["CPUExecutionProvider"]
    session = ort.InferenceSession(str(weights), sess_options=options, providers=providers)
    if session.get_providers()[0] != providers[0]:
        raise RuntimeError(f"Không nạp được {weights.name} vào {providers[0]}.")
    session.disable_fallback()
    return session
