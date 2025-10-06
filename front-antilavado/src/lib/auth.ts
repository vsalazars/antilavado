// src/lib/auth.ts
export type UserRole = "administrador" | "cliente";

export type AuthUser = {
  id: number;
  nombre: string;
  apellidos: string;
  correo: string;
  rol: UserRole;
  token?: string;
};

export function saveUser(user: AuthUser) {
  if (typeof window === "undefined") return;
  localStorage.setItem("user", JSON.stringify(user));
}

export function getUser(): AuthUser | null {
  if (typeof window === "undefined") return null;
  const raw = localStorage.getItem("user");
  return raw ? (JSON.parse(raw) as AuthUser) : null;
}

export function clearUser() {
  if (typeof window === "undefined") return;
  localStorage.removeItem("user");
}
