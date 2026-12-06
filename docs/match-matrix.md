# Match matrix (fixtures)

Points per dimension, summed to the score. A member below the 60 bar is kept and
labelled `low`; a hard filter removes the member entirely (listed under the item).

### I01 · 虚构市软件企业研发补贴（示例条目一）

| Company | Ind | Qual | Region | Size | Policy | Score | Relevance |
|---|---:|---:|---:|---:|---:|---:|---:|
| M01 虚构科技一号（不存在的公司） | 40 | 25 | 20 | 10 | 5 | 100 | high_relevance |
| M10 虚构文创十号（不存在的公司） | 40 | 25 | 20 | 10 | 5 | 100 | high_relevance |
| M06 虚构教育六号（不存在的公司） | 40 | 25 | 20 | 10 | 0 | 95 | high_relevance |

Excluded: 7 — M02=qualification_missing, M03=region_mismatch, M04=region_mismatch, M05=personalization_opt_out, M07=qualification_missing, M08=membership_not_active, M09=region_mismatch

### I02 · 虚构全国高新技术企业税收优惠（示例条目二）

| Company | Ind | Qual | Region | Size | Policy | Score | Relevance |
|---|---:|---:|---:|---:|---:|---:|---:|
| M01 虚构科技一号（不存在的公司） | 40 | 25 | 20 | 10 | 5 | 100 | high_relevance |
| M03 虚构能源三号（不存在的公司） | 40 | 25 | 20 | 10 | 5 | 100 | high_relevance |
| M06 虚构教育六号（不存在的公司） | 40 | 25 | 20 | 10 | 0 | 95 | high_relevance |
| M10 虚构文创十号（不存在的公司） | 40 | 25 | 20 | 0 | 0 | 85 | high_relevance |

Excluded: 6 — M02=qualification_missing, M04=qualification_missing, M05=personalization_opt_out, M07=qualification_missing, M08=membership_not_active, M09=qualification_missing

### I03 · 虚构市人才引进支持（示例条目三）

| Company | Ind | Qual | Region | Size | Policy | Score | Relevance |
|---|---:|---:|---:|---:|---:|---:|---:|
| M09 虚构金融九号（不存在的公司） | 40 | 25 | 20 | 10 | 0 | 95 | high_relevance |
| M04 虚构医疗四号（不存在的公司） | 0 | 25 | 20 | 10 | 5 | 60 | suggested |

Excluded: 8 — M01=region_mismatch, M02=region_mismatch, M03=region_mismatch, M05=personalization_opt_out, M06=region_mismatch, M07=region_mismatch, M08=membership_not_active, M10=region_mismatch

### I04 · 虚构省制造业数字化转型补贴（示例条目四）

_No member passes the filters._

Excluded: 10 — M01=region_mismatch, M02=region_mismatch, M03=region_mismatch, M04=region_mismatch, M05=personalization_opt_out, M06=region_mismatch, M07=region_mismatch, M08=membership_not_active, M09=region_mismatch, M10=region_mismatch

### I05 · 虚构区绿色低碳专项（示例条目五）

| Company | Ind | Qual | Region | Size | Policy | Score | Relevance |
|---|---:|---:|---:|---:|---:|---:|---:|
| M02 虚构制造二号（不存在的公司） | 40 | 25 | 20 | 10 | 0 | 95 | high_relevance |

Excluded: 9 — M01=region_mismatch, M03=region_mismatch, M04=region_mismatch, M05=personalization_opt_out, M06=region_mismatch, M07=region_mismatch, M08=membership_not_active, M09=region_mismatch, M10=region_mismatch
