export const ROLE_OPTIONS = [
  {
    value: "individual",
    label: "Individual",
    icon: "👤",
    description: "Personal file workspace"
  },
  {
    value: "team",
    label: "Team / Organization",
    icon: "👥",
    description: "Collaborate with your team"
  },
  {
    value: "guest",
    label: "Guest / External User",
    icon: "✉️",
    description: "Access files shared with you"
  },
  {
    value: "admin",
    label: "Admin",
    icon: "🛡️",
    description: "Existing administrators only"
  }
];

export const REGISTRATION_ROLES = ROLE_OPTIONS.filter(
  role => role.value !== "admin"
);

export function canonicalizeRole(role) {
  return role === "user" ? "individual" : role;
}

export function verifySelectedLoginRole(selectedRole, storedRole) {
  const actualRole = canonicalizeRole(storedRole);
  const actualRoleOption = ROLE_OPTIONS.find(
    role => role.value === actualRole
  );
  const selectedRoleOption = ROLE_OPTIONS.find(
    role => role.value === selectedRole
  );

  if (!actualRoleOption || !selectedRoleOption) {
    throw new Error(
      "This account has an unsupported role. Please contact an administrator."
    );
  }

  if (selectedRole !== actualRole) {
    throw new Error(
      `This account is registered as ${actualRoleOption.label}, but you selected ${selectedRoleOption.label}. Select the matching role and try again.`
    );
  }

  return actualRole;
}

export function buildLoginFormData(email, password) {
  const formData = new URLSearchParams();
  formData.append("username", email);
  formData.append("password", password);
  return formData;
}

export function buildRegistrationPayload({ name, email, password, role }) {
  if (!REGISTRATION_ROLES.some(option => option.value === role)) {
    throw new Error(
      "Admin accounts cannot be created through public registration. Ask an administrator to assign that role."
    );
  }

  return {
    name: name.trim(),
    email: email.trim(),
    password,
    role
  };
}
