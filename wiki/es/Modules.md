# Cartas externas y dependencias

[English](../Modules.md) | [Português](../pt/Modules.md) | **Español**

Una carta de biblioteca comienza con el nombre del módulo y contiene importaciones y funciones, sin instrucciones ejecutables en el cuerpo principal.

```ltr
Dear Geometry,
    Define Area(w: Int, h: Int): Int,
        Return w * h.
    End.
Sincerely, Developer.
```

Guárdala como `Geometry.ltr` junto a la carta de entrada:

```ltr
Dear Main,
    From Geometry, import Area.
    Say Area(5, 8).
Sincerely, Developer.
```

Ejecuta `./mailman run examples/modules/main.ltr` para probar el ejemplo completo. Usa `mailman check` para verificar bibliotecas. Las importaciones preceden a las definiciones, seleccionan una función cada vez y distinguen mayúsculas de minúsculas. Los nombres importados no pueden coincidir con funciones locales. Las funciones auxiliares de distintos módulos pueden compartir nombre; sus símbolos están aislados. Las importaciones no se reexportan. Se rechazan las dependencias circulares y las llamadas a funciones aún no declaradas.

## Dependencias registradas

Mailman busca primero en el directorio de la carta de entrada y luego en `std/modules/` de la toolchain. Para módulos ausentes consulta `letter.json` junto a la entrada. Ejemplo de estructura (sustituye la URL y la suma ilustrativas por valores reales):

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

La URL debe ser HTTPS directa, sin redirecciones. Se exige una versión exacta y SHA-256. Mailman comprueba el hash antes de guardar la carta en `.letter/cache/` y vuelve a comprobar los archivos almacenados. Define `LATTER_OFFLINE=1` para prohibir descargas. Las dependencias no registradas nunca se buscan en internet. Solo se usa el manifiesto del proyecto de entrada, incluso para dependencias transitivas.

## Implementación actual

Las cartas externas requieren Python 3 para el resolvedor de Mailman. Resuelve el grafo de dependencias y genera una única carta temporal con símbolos aislados para el compilador nativo existente. Funciona en las cuatro generaciones; el bootstrap Assembly independiente sigue sin requerir Python. La fuente combinada está limitada a 64 KiB y 256 funciones. No es compilación separada, un registro remoto ni un gestor Postman completo. Kernel conserva el flujo de Letter OS. La gramática de Zed puede necesitar una actualización para la sintaxis externa.

[Índice de referencia](Home.md)
