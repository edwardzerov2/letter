# Cartas externas e dependências

[English](../Modules.md) | **Português** | [Español](../es/Modules.md)

Uma carta de biblioteca começa com o nome do módulo e contém importações e funções, sem instruções executáveis no corpo principal.

```ltr
Dear Geometry,
    Define Area(w: Int, h: Int): Int,
        Return w * h.
    End.
Sincerely, Developer.
```

Salve como `Geometry.ltr` ao lado da carta de entrada:

```ltr
Dear Main,
    From Geometry, import Area.
    Say Area(5, 8).
Sincerely, Developer.
```

Execute `./mailman run examples/modules/main.ltr` para testar o exemplo completo. Use `mailman check` para verificar bibliotecas. As importações vêm antes das definições, selecionam uma função por vez e diferenciam maiúsculas e minúsculas. Nomes importados não podem conflitar com funções locais. Funções auxiliares de módulos diferentes podem ter o mesmo nome; seus símbolos são isolados. Importações não são reexportadas. Dependências circulares e chamadas a funções ainda não declaradas são rejeitadas.

## Dependências registradas

O Mailman procura primeiro no diretório da carta de entrada e depois em `std/modules/` da toolchain. Para módulos ausentes, consulta `letter.json` ao lado da entrada. Exemplo de estrutura (substitua a URL e o checksum ilustrativos por valores reais):

```json
{
  "dependencies": {
    "Geometry": {
      "version": "1.0.0",
      "url": "https://example.invalid/Geometry.ltr",
      "sha256": "0000000000000000000000000000000000000000000000000000000000000000"
    }
  }
}
```

A URL precisa ser HTTPS direta, sem redirecionamentos. É obrigatória uma versão exata e o SHA-256. O Mailman valida o hash antes de armazenar a carta em `.letter/cache/` e revalida arquivos em cache. Defina `LATTER_OFFLINE=1` para proibir downloads. Dependências não registradas nunca são buscadas na internet. Só o manifesto do projeto de entrada é usado, inclusive para dependências transitivas.

## Implementação atual

Cartas externas exigem Python 3 para o resolvedor do Mailman. Ele resolve o grafo de dependências e gera uma única carta temporária com símbolos isolados para o compilador nativo existente. Funciona nas quatro gerações; o bootstrap Assembly independente continua sem exigir Python. A fonte combinada está limitada a 64 KiB e 256 funções. Não é compilação separada, registro remoto ou gerenciador Postman completo. O alvo Kernel mantém o fluxo do Letter OS. A gramática do Zed pode precisar de atualização para a sintaxe externa.

[Índice de referência](Home.md)
