---
description: 'Orquestador del flujo de entrega: reconoce el momento (pensar la tarea,
  dejarla escrita, continuar una issue, guardar un trozo, que la revisen, revisar
  una pull request, cambios pedidos u otra pasada) y llama a la skill o al subagente
  que toca. Al dejar la tarea escrita abre la issue, la rama y la pull request en
  draft con las skills de git y forge, y arranca el ciclo de spec, código y tests;
  un chore o docs pequeño va por el ciclo lite. Una sesión lleva una sola issue. En
  simple mode trabaja en staging, una tarea cada vez, y abre la pull request sin draft.
  Úsala en cuanto la persona pide cualquiera de esos momentos.'
---

Carga la skill `delivery-workflow` y ejecútala con estos argumentos: $ARGUMENTS