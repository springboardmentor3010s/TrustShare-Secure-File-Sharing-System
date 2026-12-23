import assert from "node:assert/strict";
import test from "node:test";

import {
  ROLE_OPTIONS,
  REGISTRATION_ROLES,
  buildLoginFormData,
  buildRegistrationPayload,
  verifySelectedLoginRole
} from "../src/authRoles.js";

test("all four roles can be selected when they match the stored account role", () => {
  for (const { value } of ROLE_OPTIONS) {
    assert.equal(verifySelectedLoginRole(value, value), value);
  }
});

test("every role mismatch is rejected without changing the stored role", () => {
  for (const selected of ROLE_OPTIONS) {
    for (const stored of ROLE_OPTIONS) {
      if (selected.value === stored.value) continue;

      assert.throws(
        () => verifySelectedLoginRole(selected.value, stored.value),
        new RegExp(`${stored.label}.*${selected.label}`)
      );
    }
  }
});

test("legacy user role remains compatible with the Individual login choice", () => {
  assert.equal(verifySelectedLoginRole("individual", "user"), "individual");
});

test("login request contains credentials only, never a client-selected role", () => {
  assert.deepEqual(
    [...buildLoginFormData("person@example.test", "password123").entries()],
    [
      ["username", "person@example.test"],
      ["password", "password123"]
    ]
  );
});

test("public registration supports Individual, Team, and Guest only", () => {
  assert.deepEqual(
    REGISTRATION_ROLES.map(role => role.value),
    ["individual", "team", "guest"]
  );

  for (const { value } of REGISTRATION_ROLES) {
    assert.equal(
      buildRegistrationPayload({
        name: " Example ",
        email: " person@example.test ",
        password: "password123",
        role: value
      }).role,
      value
    );
  }

  assert.throws(
    () => buildRegistrationPayload({
      name: "Admin",
      email: "admin@example.test",
      password: "password123",
      role: "admin"
    }),
    /cannot be created through public registration/
  );
});
