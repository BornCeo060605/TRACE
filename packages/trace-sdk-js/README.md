# `@trace-sec/sdk`

Lightweight zero-dependency TypeScript / Node.js / Edge SDK for routing AI agent tool calls through the TRACE Controlled Execution Gateway.

```ts
import { TraceClient, protectTool } from "@trace-sec/sdk";

const trace = new TraceClient({
  baseUrl: "http://localhost:8000/api/v1",
  apiKey: process.env.TRACE_API_KEY!,
  agentId: "agent-uuid",
  organizationId: "org-uuid",
});

const safeTransfer = protectTool(
  trace,
  { toolName: "wire_transfer", operation: "EXTERNAL_SEND", targetFromArgs: (a) => `accounts/${a.to}` },
  async (args) => ({ transferred: args.amount, to: args.to })
);
```
