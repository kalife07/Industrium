import { expect, it } from "vitest";

import { visitorAddress } from "./visitor";

const from = (value: string) =>
  visitorAddress(new Headers({ "x-forwarded-for": value }), "X-Forwarded-For");

it("reads the address of the visitor", () => {
  expect(from("203.0.113.7")).toBe("203.0.113.7");
  expect(from("2001:db8::7")).toBe("2001:db8::7");
});

it("takes the last address of a list, because a visitor can write the first ones", () => {
  expect(from("198.51.100.1, 203.0.113.7")).toBe("203.0.113.7");
});

it("ignores anything that isn't an address", () => {
  expect(from("unknown")).toBeNull();
  expect(from("")).toBeNull();
  expect(visitorAddress(new Headers({ "x-real-ip": "203.0.113.7" }), "x-forwarded-for")).toBeNull();
});
