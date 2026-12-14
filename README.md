# dataproof

Training-data provenance and license lineage verifier。零依赖 Python 3.10+，text/json 双出口共用同一份 Report，任何结论都带证据行。

## 为什么存在

License compatibility is a conservative explicit matrix, not a legal opinion. / Lineage is a DAG; Kahn topological sort emits a deterministic order plus cycle nodes.

## 三步跑通

```bash
cd dataproof
python -m pip install -e .
python -m dataproof --manifest config/example.json
python -m dataproof --manifest config/example.json --format json
python -m dataproof --manifest config/example.json --fail-on critical
```

## 输出

- text：人读报告，含每条 finding 的证据行与 note。
- json：机器消费，字段与 text 来自同一对象；`--fail-on` 控制退出码。
- 零命中时强制输出 note："未命中不等于安全"。

## 设计要点

- License compatibility is a conservative explicit matrix, not a legal opinion.
- Lineage is a DAG; Kahn topological sort emits a deterministic order plus cycle nodes.
- The provenance hash chain binds id + content hash in that order, so reordering changes the proof.

## 许可

MIT
