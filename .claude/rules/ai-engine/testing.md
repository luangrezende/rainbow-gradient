---
paths:
  - "**/*test*/**"
  - "**/*.test.*"
  - "**/*.spec.*"
  - "**/*Tests.cs"
  - "**/*_test.go"
  - "**/tests/**"
---

# Testes
- Um comportamento por teste; nome diz cenário e resultado.
- Teste novo deve falhar sem o código que protege.
- Sem sleep fixo, sem dependência de ordem; flaky se investiga.
- Proibido desligar, pular ou afrouxar teste para passar.
