// Run with: node --test tests/md.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";

const { markdown, highlight } = createRequire(import.meta.url)("../app/static/md.js");

test("escapes HTML and blocks script injection", () => {
  const html = markdown("<script>alert(1)</script> and [x](javascript:alert(1))");
  assert.ok(!html.includes("<script>"));
  assert.ok(!html.includes('href="javascript'));
});

test("renders bullets, bold, inline code and figure links", () => {
  const html = markdown("**Result**\n\n- churn is `31%` (see Fig. 2)\n- tenure matters");
  assert.match(html, /<strong>Result<\/strong>/);
  assert.match(html, /<li>churn is <code>31%<\/code> \(see <a class="figref" href="#fig-2">Fig\. 2<\/a>\)<\/li>/);
  assert.equal((html.match(/<li>/g) || []).length, 2);
});

test("renders pipe tables", () => {
  const html = markdown("| model | auc |\n|---|---|\n| gbm | 0.84 |\n| dummy | 0.50 |");
  assert.match(html, /<th>model<\/th><th>auc<\/th>/);
  assert.equal((html.match(/<tr>/g) || []).length, 3);
});

test("code inside backticks is not styled as markdown", () => {
  assert.match(markdown("use `a*b*c` here"), /<code>a\*b\*c<\/code>/);
});

test("fenced code is escaped, python is highlighted", () => {
  const html = markdown("```python\nif x < 3:  # hi\n    print('a')\n```");
  assert.match(html, /<span class="tk-k">if<\/span>/);
  assert.match(html, /&lt; <span class="tk-n">3<\/span>/);
  assert.match(html, /<span class="tk-c"># hi<\/span>/);
});

test("highlight never loses text", () => {
  const code = "df['a'] = df.b.str.len() > 2  # <tag> & \"q\"";
  const plain = highlight(code).replace(/<[^>]+>/g, "")
    .replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&amp;/g, "&");
  assert.equal(plain, code);
});
