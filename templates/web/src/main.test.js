import { test } from "node:test";
import assert from "node:assert/strict";
import { greet, mount } from "./main.js";

test("greet", () => {
  assert.equal(greet("World"), "Hello, World!");
});

test("mount returns false without a document", () => {
  assert.equal(mount(undefined), false);
});

test("mount writes into the target element", () => {
  const el = { textContent: "" };
  const doc = { getElementById: (id) => (id === "out" ? el : null) };
  assert.equal(mount(doc), true);
  assert.equal(el.textContent, "Hello, WishCode!");
});
