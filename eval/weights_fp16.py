"""Store weights as fp16 (half the download) but compute in fp32: each large float32 initializer becomes an fp16 initializer plus a Cast node.
usage: weights_fp16.py <model-name>   -> models/<name>.w16.onnx"""
import sys, numpy as np, onnx
from onnx import numpy_helper, helper, TensorProto
name = sys.argv[1]
m = onnx.load(f"models/{name}.fp32.onnx")
new_init, casts = [], []
for t in m.graph.initializer:
    if t.data_type == TensorProto.FLOAT and np.prod(t.dims) >= 256:
        a = numpy_helper.to_array(t).astype(np.float16)
        h = numpy_helper.from_array(a, t.name + "__h")
        new_init.append(h)
        casts.append(helper.make_node("Cast", [h.name], [t.name], to=TensorProto.FLOAT, name=t.name + "__cast"))
    else:
        new_init.append(t)
del m.graph.initializer[:]
m.graph.initializer.extend(new_init)
nodes = list(m.graph.node)
del m.graph.node[:]
m.graph.node.extend(casts + nodes)
onnx.save(m, f"models/{name}.w16.onnx")
import os; print(os.path.getsize(f"models/{name}.w16.onnx") / 1e6, "MB")
