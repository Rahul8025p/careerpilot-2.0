import { NextRequest, NextResponse } from "next/server";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

async function proxyRequest(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> }
) {
  const { path } = await context.params;
  let backendBase = (
    process.env.BACKEND_INTERNAL_URL || "http://127.0.0.1:8000"
  )
    .trim()
    .replace(/\/+$/, "");
  if (!backendBase.startsWith("http://") && !backendBase.startsWith("https://")) {
    backendBase = `https://${backendBase}`;
  }

  const targetPath = path.join("/");
  const search = request.nextUrl.search || "";
  const targetUrl = `${backendBase}/api/v1/${targetPath}${search}`;

  const forwardHeaders = new Headers();
  const auth = request.headers.get("authorization");
  if (auth) forwardHeaders.set("authorization", auth);
  const contentType = request.headers.get("content-type");
  if (contentType) forwardHeaders.set("content-type", contentType);

  const hasBody = !["GET", "HEAD"].includes(request.method);
  const bodyBuffer = hasBody ? await request.arrayBuffer() : undefined;

  try {
    const backendRes = await fetch(targetUrl, {
      method: request.method,
      headers: forwardHeaders,
      body: bodyBuffer && bodyBuffer.byteLength > 0 ? bodyBuffer : undefined,
    });

    if (backendRes.status === 204) {
      return new NextResponse(null, { status: 204 });
    }

    const resHeaders = new Headers();
    const resContentType = backendRes.headers.get("content-type");
    if (resContentType) resHeaders.set("content-type", resContentType);

    const payload = await backendRes.arrayBuffer();
    return new NextResponse(payload, {
      status: backendRes.status,
      headers: resHeaders,
    });
  } catch (err) {
    return NextResponse.json(
      {
        error: {
          code: "BACKEND_UNREACHABLE",
          message:
            err instanceof Error
              ? `Could not reach backend API: ${err.message}`
              : "Could not reach backend API.",
        },
      },
      { status: 502 }
    );
  }
}

export const GET = proxyRequest;
export const POST = proxyRequest;
export const PATCH = proxyRequest;
export const PUT = proxyRequest;
export const DELETE = proxyRequest;
