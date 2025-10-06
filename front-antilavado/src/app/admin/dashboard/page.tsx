// src/app/admin/dashboard/page.tsx
import { headers, cookies } from "next/headers";
import { redirect } from "next/navigation";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

type UserRole = "administrador" | "cliente";
type User = {
  id: number;
  nombre: string;
  apellidos: string;
  correo: string;
  rol: UserRole;
};

async function getMe() {
  // ✅ APIs dinámicas deben esperarse
  const hdrs = await headers();
  const host = hdrs.get("x-forwarded-host") ?? hdrs.get("host") ?? "localhost:3000";
  const proto = hdrs.get("x-forwarded-proto") ?? "http";
  const base = `${proto}://${host}`;
  const url = `${base}/api/auth/me`;

  const cookieStore = await cookies();
  const cookieHeader = cookieStore
    .getAll()
    .map((c) => `${c.name}=${encodeURIComponent(c.value)}`)
    .join("; ");

  const res = await fetch(url, {
    headers: { cookie: cookieHeader },
    cache: "no-store",
  });

  if (!res.ok) return null;
  const user = (await res.json()) as User;
  return user;
}

export default async function AdminDashboardPage() {
  const user = await getMe();
  if (!user || user.rol !== "administrador") {
    redirect("/");
  }

  return (
    <main className="max-w-5xl mx-auto px-6 py-10 space-y-8">
      <header className="flex items-center justify-between border-b pb-4">
        <h1 className="text-2xl font-semibold">Panel del Administrador</h1>
        <form action="/api/auth/logout" method="post">
          <button
            type="submit"
            className="inline-flex items-center rounded-md border px-3 py-2 text-sm"
          >
            Cerrar sesión
          </button>
        </form>
      </header>

      <section className="grid gap-6 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Bienvenido</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-sm text-muted-foreground">
              Sesión: <b>{user.nombre} {user.apellidos}</b> ({user.correo})
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Resumen del sistema</CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-sm text-muted-foreground">
              Aquí verás estadísticas, usuarios y documentos.
            </p>
          </CardContent>
        </Card>
      </section>

      {/* Acciones rápidas */}
      <section className="grid gap-6 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Documentos</CardTitle>
          </CardHeader>
          <CardContent className="flex items-center justify-between gap-4">
            <p className="text-sm text-muted-foreground">
              Sube nuevos PDFs por tipo (norma, lineamiento, guía, etc.) y registra sus metadatos.
            </p>
            <Button asChild>
              <Link href="/admin/documentos">Subir documento</Link>
            </Button>
          </CardContent>
        </Card>
      </section>
    </main>
  );
}
