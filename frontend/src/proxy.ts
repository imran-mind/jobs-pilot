import { NextResponse, type NextRequest } from "next/server";

const SESSION_COOKIE = "jp_session";
const PROTECTED = ["/matches", "/profile", "/digests", "/settings", "/onboarding"];

/** Redirects to /sign-in when there is no session cookie. The API still checks the session. */
export function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  const needsSession = PROTECTED.some((p) => pathname === p || pathname.startsWith(`${p}/`));
  if (needsSession && !request.cookies.has(SESSION_COOKIE)) {
    const url = request.nextUrl.clone();
    url.pathname = "/sign-in";
    url.search = "";
    return NextResponse.redirect(url);
  }
  return NextResponse.next();
}

export const config = {
  matcher: ["/((?!api|_next/static|_next/image|favicon.ico).*)"],
};
