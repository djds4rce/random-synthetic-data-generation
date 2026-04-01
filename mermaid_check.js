const { JSDOM } = require("jsdom");

const dom = new JSDOM(
  '<!DOCTYPE html><html><body></body></html>',
  { runScripts: "dangerously" }
);
global.document = dom.window.document;
global.window = dom.window;
global.navigator = dom.window.navigator;
global.Element = dom.window.Element;

const mermaid = require("mermaid").default;
mermaid.initialize({ startOnLoad: false });

const MAX_CONCURRENT = 5;
let pending = 0;
let drained = false;

async function validate(code) {
  try {
    await mermaid.parse(code);
    return { valid: true };
  } catch (e) {
    const msg = (e.message || String(e)).split("\n")[0].substring(0, 120);
    return { valid: false, error: msg };
  }
}

function processLine(line) {
  if (!line.trim()) return;
  let req;
  try {
    req = JSON.parse(line);
  } catch {
    respond({ id: null, valid: false, error: "Invalid JSON" });
    return;
  }

  pending++;
  validate(req.code)
    .then((result) => {
      respond({ id: req.id, ...result });
    })
    .catch((e) => {
      respond({ id: req.id, valid: false, error: String(e).substring(0, 120) });
    })
    .finally(() => {
      pending--;
      if (drained && pending === 0) {
        process.exit(0);
      }
    });
}

function respond(obj) {
  process.stdout.write(JSON.stringify(obj) + "\n");
}

process.stdin.setEncoding("utf-8");
let buffer = "";

process.stdin.on("data", (chunk) => {
  buffer += chunk;
  const lines = buffer.split("\n");
  buffer = lines.pop();
  for (const line of lines) {
    if (line.trim()) processLine(line);
  }
});

process.stdin.on("end", () => {
  if (buffer.trim()) processLine(buffer);
  if (pending === 0) {
    process.exit(0);
  } else {
    drained = true;
  }
});
