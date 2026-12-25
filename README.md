# dataproof


[![ci](https://github.com/xuange-hu/dataproof/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/xuange-hu/dataproof/actions/workflows/ci.yml) [![v1](https://img.shields.io/badge/tag-v1-blue)](https://github.com/xuange-hu/dataproof/releases/tag/v1)

Training-data provenance and license lineage verifier。零依赖 Python 3.10+，text/json 双出口共用同一份 Report，任何结论都带证据行。

## 为什么存在

License compatibility is a conservative explicit matrix, not a legal opinion. / Lineage is a DAG; Kahn topological sort emits a deterministic order plus cycle nodes.

## 三步跑通

```bash
cd dataproof
python -m pip install "dataproof @ git+https://github.com/xuange-hu/dataproof@v1"
python -m dataproof --manifest config/example.json
python -m dataproof --manifest config/example.json --format json
python -m dataproof --manifest config/example.json --fail-on critical
```

第一条命令输出：

```text
dataproof report
  datasets    : 2
  findings    : 1
  order       : raw-web, clean-corpus
  proof       : a787a95821a06ff24928617d248b097a95b450299d940837416daab80d2ad1da
  [critical] DP001 example.json:4 license conflict
             evidence: id=clean-corpus license=MIT parent=raw-web parent_license=CC-BY-SA-4.0
  note: license matrix is a conservative subset; legal review is still required
```

## 输出

- text：人读报告，含每条 finding 的证据行与 note。
- json：机器消费，字段与 text 来自同一对象；`--fail-on` 控制 findings 退出码；解析或 I/O 错误固定退出 2。
- 零命中时强制输出 note："未命中不等于安全"。

## 设计要点

- License compatibility is a conservative explicit matrix, not a legal opinion.
- Lineage is a DAG; Kahn topological sort emits a deterministic order plus cycle nodes.
- The provenance hash chain binds id + content hash in that order, so reordering changes the proof.

## 许可

MIT
