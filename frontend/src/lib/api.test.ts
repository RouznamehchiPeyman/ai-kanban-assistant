import { afterEach, vi } from "vitest";
import {
  fetchBoard,
  fetchCurrentUser,
  signIn,
  signOut,
  signUp,
} from "@/lib/api";

const jsonResponse = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status });

describe("api", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("uses the API error detail when the body is JSON", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ detail: "User not found" }), {
          status: 404,
        })
      )
    );

    await expect(fetchBoard()).rejects.toThrow("User not found");
  });

  it("falls back to the status when the error body is not JSON", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response("Internal Server Error", { status: 500 })
      )
    );

    await expect(fetchBoard()).rejects.toThrow("The request failed (500).");
  });

  it("posts credentials to the login and signup endpoints", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse({ username: "alice" }))
      .mockResolvedValueOnce(jsonResponse({ username: "bob" }, 201));
    vi.stubGlobal("fetch", fetchMock);

    await expect(signIn("alice", "secret password")).resolves.toBe("alice");
    await expect(signUp("bob", "other password")).resolves.toBe("bob");

    expect(fetchMock.mock.calls.map(([url, init]) => [url, init.method])).toEqual([
      ["/api/auth/login", "POST"],
      ["/api/auth/signup", "POST"],
    ]);
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({
      username: "alice",
      password: "secret password",
    });
  });

  it("reads the current user, signs out, and uses the session board path", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse({ username: "alice" }))
      .mockResolvedValueOnce(new Response(null, { status: 204 }))
      .mockResolvedValueOnce(jsonResponse({ columns: [], cards: {} }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(fetchCurrentUser()).resolves.toBe("alice");
    await signOut();
    await fetchBoard();

    expect(fetchMock.mock.calls.map(([url, init]) => [url, init?.method])).toEqual([
      ["/api/auth/me", undefined],
      ["/api/auth/logout", "POST"],
      ["/api/board", undefined],
    ]);
  });

  it("reports the sign-in error from the API", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          jsonResponse({ detail: "Incorrect username or password." }, 401)
        )
    );

    await expect(signIn("alice", "wrong")).rejects.toThrow(
      "Incorrect username or password."
    );
  });
});
