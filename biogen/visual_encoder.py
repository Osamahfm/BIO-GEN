"""Pinned offline DINOv2 feature extractor shared by species and condition heads."""
from functools import lru_cache
import json,hashlib
from .settings import MODELS

@lru_cache(maxsize=1)
def load():
    import torch
    from transformers import AutoImageProcessor,AutoModel
    folder=MODELS/'recognition-backbone';record=json.loads((folder/'provenance.json').read_text())
    for name,size,expected in record['files']:
        if hashlib.sha256((folder/name).read_bytes()).hexdigest()!=expected:raise RuntimeError('Recognition backbone checksum verification failed.')
    torch.set_num_threads(4)
    processor=AutoImageProcessor.from_pretrained(str(folder),local_files_only=True,use_fast=False)
    network=AutoModel.from_pretrained(str(folder),local_files_only=True).eval()
    class Features(torch.nn.Module):
        def forward(self,pixels):
            h=network(pixel_values=pixels).last_hidden_state
            return torch.cat([h[:,0],h[:,1:].mean(1)],dim=1)
    def transform(image):return processor(images=image,return_tensors='pt')['pixel_values'][0]
    return Features().eval(),transform,hashlib.sha256((folder/'model.safetensors').read_bytes()).hexdigest()
