# API 规范

- 版本：URL 前缀或 Header；向后兼容优先。
- 幂等：写操作提供幂等键；错误码分层（4xx/5xx）。
- 分页：`limit/offset` 或 `cursor`；统一列表响应结构。

