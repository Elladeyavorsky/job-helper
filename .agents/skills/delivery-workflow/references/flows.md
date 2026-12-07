# Flujos ocasionales del orquestador

Lee esta referencia solo cuando el momento o el paso activo sea uno de los de abajo (`Simple mode`, `Cambios pedidos`, `Ciclo lite`, `Consultas legales` o `Otra pasada`).

## Simple mode

Una persona sola trabaja en `staging`, una tarea cada vez, y lleva cada una a la rama por defecto (`Rama por defecto:` de `check-status`) con una pull request que fusiona ella. El modo se activa y se quita con `setup-simple-mode` (no edites `.delivery-workflow.yml` a mano).

- **Una tarea cada vez:** antes de crear la issue, mira la línea `Pull request:`. Si nombra una abierta de `staging`, o dice que no se pudo consultar, para y dilo: la tarea nueva espera a que la abierta se fusione o se cierre.
- **Dejarla escrita:**
  - pasos 1 y 2: iguales al modo equipo;
  - paso 3: `pull-changes --simple` (adelanta `staging` y cambia a ella);
  - paso 4: no se lanza `manage-branch`;
  - paso 5: `manage-empty-commit --simple`;
  - paso 7: `manage-pr --simple-mode` (sin draft, desde `staging` contra la rama por defecto);
  - paso 9: con «solo git», para con la pull request abierta y enlazada, y di que no se fusiona hasta terminar el trabajo.
- **Final del ciclo (paso 12):** no se piden revisores. Si la issue tiene una línea `Revisan:`, dilo. Di que la pull request está lista, que puede revisarla antes con «revisa la PR N» y que la persona la fusiona con merge commit para que `staging` y la rama por defecto no diverjan.
- **Si el ciclo falla:** la pull request sigue abierta. Di que no se fusiona hasta que otra pasada lo resuelva.
- **Cambios pedidos en simple mode:** la persona los pide en el chat («la PR pide cambios»); no se espera `CHANGES_REQUESTED`. Puede describirlos en el mismo mensaje («la PR pide cambios: añade un test con decimales»), dejarlos en la pull request o las dos cosas. La línea `Pull request:` tiene que nombrar la abierta de `staging` y su issue. Con la pull request ya fusionada, o si el cambio afecta a varias tareas, va en una issue nueva. Lanza `pull-changes --simple` y sigue «Cambios pedidos» con estas diferencias:
  - paso 1: `issue-spec reviews N --simple --summary` (cuenta los hilos sin resolver y comentarios generales posteriores a la última revisión, incluidos los del autor). Si no hay cambios pedidos, no nombra cuentas omitidas y el mensaje no describe ninguno, para y dilo;
  - paso 2: el encargo de `concept-developer` dice además `simple mode` y, si el mensaje describe cambios, los lleva con las palabras de la persona;
  - paso 5: no se piden revisiones y la task de pedirlas queda sin marcar. Pide a la persona que resuelva los hilos atendidos y di que fusiona con merge commit.
- **Guardar un trozo y otra pasada:** los commits van en `staging`. Antes del commit, comprueba que `check-status` dice esa rama; si dice otra, lanza `pull-changes --simple`.

## Cambios pedidos

Si `check-status` dice `CHANGES_REQUESTED` y nombra la issue, reutiliza esa issue sin reescribir su cuerpo:

1. `issue-spec reviews N --summary` deja la cuenta de cambios pedidos, quién los pide, las cuentas omitidas y el aviso de texto oculto, sin el texto de la revisión: tú no lo lees, solo `concept-developer`. Si nombra cuentas omitidas, enseña sus logins a la persona y pregunta cuáles aprueba tras leer sus comentarios en la PR; con las aprobadas, repite con `--accept login1,login2`. Si avisa de texto oculto, díselo. Si no queda ningún cambio pedido, para y dilo. Los logins de `Piden cambios:` son a quienes pides la revisión en el paso 5.
2. Lanza `concept-developer` (ronda 0, encargo de revisión y de cambios pedidos, con los logins aprobados si los hay): rellena las plantillas de spec, plan y tasks solo con lo pedido y las publica con `issue-spec revision N`. Guarda la huella que devuelve.
3. Ejecuta el ciclo con `--revision` y esa huella en cada encargo.
4. Lanza `commit-changes` con los ficheros del ciclo y el tipo de la issue (`Refs #N` en el pie), seguido de `launch-push`. Marca con `issue-spec tick N TASK-NN --expect-top HUELLA --revision` la primera task de la fase Pull request.
5. Pide la revisión como en «Que la revisen» a los logins que pidieron cambios y marca con `--revision` la segunda task de la fase Pull request.

## Ciclo lite

Para un `chore` o `docs` cuyo cambio toca como mucho dos ficheros nombrados en la issue. Si la issue no dice qué ficheros toca, pregúntalo o ve al ciclo completo.

1. **Spec corta:** Escríbela tú, sin `concept-developer`, con `assets/spec-lite.md` de `issue-spec`: un requisito, un escenario y tres tasks (el cambio, su comprobación y el commit). Guárdala con `issue-spec write` (`--spec`, `--plan` y `--tasks`). La task del cambio es de `code-developer` si toca código o configuración, y de `concept-developer` si solo toca documentación.
2. **Una ronda:** Lanza el agente de la task del cambio y un `code-tester` nuevo. Si pasa, cierra la ronda con `issue-spec close-round N FICHERO TASK-01 TASK-02 --expect-top HUELLA` (comentario `<!-- Ronda 1 -->` con su línea `Tasks:`).
3. **Sin cierre:** No hay `concept-tester` ni observaciones. Comprueba con `issue-spec trace N`, cambia el estado a `Implementada` y sigue con el commit final.
4. **Si falla o crece:** Si la ronda falla o el cambio necesita más de dos ficheros, pasa al ciclo completo: `concept-developer` (ronda 0, con las comprobaciones fallidas) sustituye la spec corta por la completa. La ronda gastada cuenta.

## Consultas legales

Cuando el reporte de `concept-developer` o de `concept-tester` trae «Consultas legales» (no gasta ronda):

1. Lanza un `legal-advisor` nuevo, una sola vez, con el bloque fijo del encargo (`Task: -`) y todas las consultas del reporte. Publica las respuestas en un comentario de la issue.
2. Si devuelve huecos, pregúntalos a la persona en una tanda, cada uno con su respuesta recomendada si la hay.
3. Lanza `concept-developer` con la ronda actual (`0` si viene de la spec), las respuestas de `legal-advisor` y las de la persona. Escribe los requisitos en la spec con `(CL-NN; artículo)` y, si la ronda es 1 o más, añade la task que los recoge. Si las respuestas llegan durante el cierre, inclúyelas en la única llamada de corrección de observaciones; si esa llamada ya se gastó, anótalas para la ronda siguiente sin repetir el cierre. Si era la ronda 9, el ciclo falla como cualquier ronda 9 con tasks pendientes.
4. Los ids `CL-NN` no se repiten en la issue: el encargo de `concept-developer` y de `concept-tester` lleva el primer id libre, que empieza en `CL-01`.

## Otra pasada y recuperación de rastro

- **Otra pasada:** Solo si la última pasada terminó `Fallida` y la persona lo confirma en este chat («otra pasada», «sí, otra»). `concept-developer` actualiza la spec y el plan con el informe y el ciclo vuelve a la ronda 1 (con `--revision` si era una revisión).
- **Rastro (`issue-spec trace N` sale con 7):** Si una ronda o un cierre cumplió esas tasks con veredicto de pasa, publica el comentario que falta (`<!-- Ronda N -->` o `<!-- Cierre -->` con su línea `Tasks:`) y repite `trace`. Si alguna no se cumplió así, para y pregunta a la persona.
