const fs = require("fs");
const path = require("path");
const { JSDOM } = require("jsdom");

const INPUT_FILE = path.join("output", "mermaid_data.jsonl");
const CLEAN_FILE = path.join("output", "mermaid_data_clean.jsonl");
const REPORT_FILE = path.join("output", "verification_report.json");

async function main() {
  const args = process.argv.slice(2);
  const inputFile = args[0] || INPUT_FILE;
  const cleanFile = args[1] || CLEAN_FILE;

  if (!fs.existsSync(inputFile)) {
    console.error(`Error: Input file not found: ${inputFile}`);
    process.exit(1);
  }

  const dom = new JSDOM(
    '<!DOCTYPE html><html><body><div id="container"></div></body></html>',
    { runScripts: "dangerously" }
  );
  global.document = dom.window.document;
  global.window = dom.window;
  global.navigator = dom.window.navigator;
  global.Element = dom.window.Element;

  const mermaid = require("mermaid").default;
  mermaid.initialize({ startOnLoad: false });

  const lines = fs.readFileSync(inputFile, "utf-8").trim().split("\n");
  console.log(`\nVerifying ${lines.length} samples...\n`);

  let valid = 0;
  let invalid = 0;
  let parseErrors = {};
  const cleanLines = [];
  const errorSamples = [];

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    let sample;
    try {
      sample = JSON.parse(line);
    } catch (e) {
      invalid++;
      errorSamples.push({ line: i + 1, error: "Invalid JSON", code: "" });
      continue;
    }

    const assistantMsg = sample.messages?.find(
      (m) => m.role === "assistant"
    );
    if (!assistantMsg) {
      invalid++;
      errorSamples.push({
        line: i + 1,
        error: "No assistant message",
        code: "",
      });
      continue;
    }

    let code = assistantMsg.content;
    const mermaidMatch = code.match(/```mermaid\s*([\s\S]*?)```/);
    if (mermaidMatch) {
      code = mermaidMatch[1].trim();
    }

    if (!code) {
      invalid++;
      errorSamples.push({ line: i + 1, error: "Empty code block", code: "" });
      continue;
    }

    try {
      await mermaid.parse(code);
      valid++;
      cleanLines.push(line);
    } catch (e) {
      invalid++;
      const errMsg = e.message || String(e).substring(0, 150);
      const shortErr = errMsg.split("\n")[0].substring(0, 100);
      parseErrors[shortErr] = (parseErrors[shortErr] || 0) + 1;
      errorSamples.push({ line: i + 1, error: shortErr, code: code.substring(0, 80) });
    }

    if ((i + 1) % 200 === 0) {
      const pct = (((i + 1) / lines.length) * 100).toFixed(1);
      console.log(
        `  Checked ${i + 1}/${lines.length} (${pct}%) | Valid: ${valid} | Invalid: ${invalid}`
      );
    }
  }

  fs.writeFileSync(cleanFile, cleanLines.join("\n") + "\n", "utf-8");

  const report = {
    input_file: inputFile,
    clean_file: cleanFile,
    total: lines.length,
    valid: valid,
    invalid: invalid,
    pass_rate: ((valid / lines.length) * 100).toFixed(1) + "%",
    error_types: Object.entries(parseErrors)
      .sort((a, b) => b[1] - a[1])
      .map(([error, count]) => ({ error, count })),
    sample_errors: errorSamples.slice(0, 50),
  };

  fs.writeFileSync(REPORT_FILE, JSON.stringify(report, null, 2), "utf-8");

  console.log(`\n${"=".repeat(50)}`);
  console.log(`VERIFICATION RESULTS`);
  console.log(`${"=".repeat(50)}`);
  console.log(`  Total samples:  ${lines.length}`);
  console.log(`  Valid:          ${valid} (${((valid / lines.length) * 100).toFixed(1)}%)`);
  console.log(`  Invalid:        ${invalid}`);
  console.log(`\nOutput:`);
  console.log(`  Clean data:     ${cleanFile}`);
  console.log(`  Report:         ${REPORT_FILE}`);

  if (Object.keys(parseErrors).length > 0) {
    console.log(`\nTop error types:`);
    Object.entries(parseErrors)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 5)
      .forEach(([err, count]) => console.log(`  [${count}x] ${err}`));
  }
  console.log();

  dom.window.close();
}

main().catch((e) => {
  console.error("Fatal error:", e);
  process.exit(1);
});
