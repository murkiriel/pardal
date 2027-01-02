# Segurança

O que é falha de segurança aqui: um arquivo de uma release trocado por outro; uma dependência ou uma ação do GitHub
comprometida; um jeito de o workflow publicar o que não devia ou de vazar um segredo; um arquivo publicado que faça mal a
quem o abre.

Dado errado não é falha de segurança: para isso, [abra uma issue](https://github.com/Murkiriel/pardal/issues/new/choose).

**Como avisar, em particular:** aba **Security** do repositório, botão **Report a vulnerability**. Se o botão não aparecer,
abra uma issue pedindo um canal, sem os detalhes. Vale a versão mais recente: a release do dia e o `main`.

**Como conferir um arquivo baixado:**

```
sha256sum -c --ignore-missing SHA256SUMS.txt          # chegou inteiro e é o da release
gh attestation verify pardal-SP.zip -R Murkiriel/pardal   # saiu do workflow deste repositório (desde janeiro de 2027)
```
