"use client";

import { useState, useMemo } from "react";
import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import { Eye, EyeOff } from "lucide-react";
import { apiFetch } from "@/lib/http";

type UserRole = "administrador" | "cliente";

type LoginResponse = {
  user?: {
    id: number;
    nombre: string;
    apellidos: string;
    correo: string;
    rol: UserRole;
  };
  // El JWT NO lo necesitamos aquí si el backend ya lo puso como cookie HttpOnly
};

export default function HomePage() {
  const API_URL = useMemo(
    () => (process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000").replace(/\/$/, ""),
    []
  );

  const [open, setOpen] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPass, setShowPass] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [message, setMessage] = useState<{ type: "ok" | "error"; text: string } | null>(null);

  async function handleLogin(e: React.FormEvent) {
    e.preventDefault();
    if (isLoading) return;
    setMessage(null);

    if (!email || !password) {
      setMessage({ type: "error", text: "Ingresa tus credenciales." });
      return;
    }

    setIsLoading(true);
    try {
      // Importante: /api/... (pasa por rewrite) y credentials: "include"
      const res = await apiFetch(`/api/auth/login`, {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });

      if (!res.ok) {
        const text = await res.text();
        throw new Error(text || "Credenciales inválidas.");
      }

      // El backend debe:
      //  - Set-Cookie: session=<JWT>; HttpOnly; Secure; SameSite=Lax/Strict
      //  - Set-Cookie: role=<administrador|cliente>; SameSite=Lax
      const data = (await res.json()) as LoginResponse;

      const rol = data.user?.rol;
      if (!rol) {
        // Si el login no envía user, opcionalmente consulta /api/auth/me
        setMessage({ type: "ok", text: "Sesión iniciada." });
      } else {
        setMessage({ type: "ok", text: `Bienvenido ${data.user!.nombre} (${rol})` });
      }

      setPassword("");
      setTimeout(() => setOpen(false), 400);

      setTimeout(() => {
        if (rol === "administrador") window.location.href = "/admin/dashboard";
        else if (rol === "cliente") window.location.href = "/cliente/dashboard";
        else window.location.href = "/"; // fallback
      }, 700);
    } catch (err: any) {
      setMessage({ type: "error", text: err?.message || "Error en inicio de sesión." });
    } finally {
      setIsLoading(false);
    }
  }

  return (
    <main className="mx-auto max-w-6xl px-4 py-12 space-y-12">
      {/* Hero */}
      <section className="rounded-2xl border p-8 bg-background shadow-sm">
        <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-8">
          <div className="max-w-2xl space-y-3">
            <h1 className="text-3xl md:text-4xl font-semibold tracking-tight">
              Repositorio especializado en normatividad antilavado
            </h1>
            <p className="text-sm text-muted-foreground leading-relaxed">
              Sistema integral para la gestión, consulta y administración de normas
              aplicables a la prevención de lavado de dinero y financiamiento al terrorismo.
            </p>
          </div>

          <Sheet open={open} onOpenChange={setOpen}>
            <SheetTrigger asChild>
              <Button size="lg" className="px-6 py-2.5 text-base font-medium">
                Iniciar sesión
              </Button>
            </SheetTrigger>

            <SheetContent side="right" className="sm:max-w-md px-6 py-8">
              <SheetHeader className="mb-6">
                <SheetTitle className="text-xl font-semibold text-foreground">
                  Acceso al sistema
                </SheetTitle>
                <SheetDescription className="text-sm text-muted-foreground">
                  Ingrese sus credenciales como <b>administrador</b> o <b>cliente</b>.
                </SheetDescription>
              </SheetHeader>

              <form onSubmit={handleLogin} className="flex flex-col gap-5">
                <div className="flex flex-col gap-2">
                  <Label htmlFor="email" className="text-sm font-medium">
                    Correo electrónico
                  </Label>
                  <Input
                    id="email"
                    type="email"
                    inputMode="email"
                    autoComplete="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="usuario@dominio.com"
                    required
                  />
                </div>

                <div className="flex flex-col gap-2">
                  <Label htmlFor="password" className="text-sm font-medium">
                    Contraseña
                  </Label>
                  <div className="relative">
                    <Input
                      id="password"
                      type={showPass ? "text" : "password"}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="••••••••"
                      autoComplete="current-password"
                      required
                      className="pr-10"
                    />
                    <button
                      type="button"
                      aria-label={showPass ? "Ocultar contraseña" : "Mostrar contraseña"}
                      onClick={() => setShowPass((s) => !s)}
                      className="absolute inset-y-0 right-0 pr-3 flex items-center text-muted-foreground hover:text-foreground transition"
                      tabIndex={-1}
                    >
                      {showPass ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                    </button>
                  </div>
                </div>

                {message && (
                  <div
                    className={`rounded-md border px-3 py-2 text-sm ${
                      message.type === "ok"
                        ? "border-green-200 bg-green-50 text-green-700"
                        : "border-red-200 bg-red-50 text-red-700"
                    }`}
                  >
                    {message.text}
                  </div>
                )}

                <SheetFooter className="mt-4">
                  <Button type="submit" className="w-full" disabled={isLoading}>
                    {isLoading ? "Verificando..." : "Entrar"}
                  </Button>
                </SheetFooter>
              </form>

              <p className="mt-8 text-xs text-muted-foreground text-center">
                API: <span className="font-mono">{API_URL}</span>
              </p>
            </SheetContent>
          </Sheet>
        </div>
      </section>

      {/* Info */}
      <section className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
        <div className="rounded-xl border p-5 shadow-sm">
          <h3 className="font-medium text-foreground">Control normativo</h3>
          <p className="text-sm text-muted-foreground mt-1">
            Consulta y gestiona documentos oficiales vigentes y versiones anteriores.
          </p>
        </div>
        <div className="rounded-xl border p-5 shadow-sm">
          <h3 className="font-medium text-foreground">Roles de acceso</h3>
          <p className="text-sm text-muted-foreground mt-1">
            Acceso diferenciado para <b>administradores</b> y <b>clientes</b>.
          </p>
        </div>
        <div className="rounded-xl border p-5 shadow-sm">
          <h3 className="font-medium text-foreground">Seguridad</h3>
          <p className="text-sm text-muted-foreground mt-1">
            Autenticación cifrada con contraseñas protegidas y validación por rol.
          </p>
        </div>
      </section>
    </main>
  );
}
