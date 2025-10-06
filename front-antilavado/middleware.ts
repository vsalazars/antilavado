import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

export function middleware(req: NextRequest) {
  const { pathname } = req.nextUrl;
  const isAdminRoute = pathname.startsWith("/admin");
  const isClienteRoute = pathname.startsWith("/cliente");

  const session = req.cookies.get("session"); // JWT httpOnly
  const role = req.cookies.get("role")?.value as "administrador" | "cliente" | undefined;

  if ((isAdminRoute || isClienteRoute) && !session) {
    const url = req.nextUrl.clone();
    url.pathname = "/";
    return NextResponse.redirect(url);
  }

  if (session) {
    if (isAdminRoute && role !== "administrador") {
      const url = req.nextUrl.clone();
      url.pathname = "/";
      return NextResponse.redirect(url);
    }
    if (isClienteRoute && role !== "cliente") {
      const url = req.nextUrl.clone();
      url.pathname = "/";
      return NextResponse.redirect(url);
    }
  }

  return NextResponse.next();
}

export const config = {
  matcher: ["/admin/:path*", "/cliente/:path*"],
};
