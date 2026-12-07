# Architecture – {{NAME}}

Diagrams for the overview page's "Architecture" section. Each ```mermaid block under a
`##` heading is shown as-is.

## Overview

```mermaid
flowchart LR
  user[User] --> app[App]
  app --> backend[Backend]
  backend --> db[(Database)]
```
