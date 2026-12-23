import { afterEach, vi } from "vitest";
import {
  clearAIChatHistory,
  createBoard,
  createCard,
  deleteBoard,
  fetchAIChatHistory,
  fetchBoard,
  fetchBoards,
  fetchCurrentUser,
  renameBoard,
  sendAIChatMessage,
  signIn,
  signOut,
  signUp,
} from "@/lib/api";

const jsonResponse = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status });

const mockFetch = (...responses: Response[]) => {
  const fetchMock = vi.fn();
  for (const response of responses) {
    fetchMock.mockResolvedValueOnce(response);
  }
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
};

describe("api", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("uses the API error detail when the body is JSON", async () => {
    mockFetch(jsonResponse({ detail: "User not found" }, 404));

    await expect(fetchBoard("board-1")).rejects.toThrow("User not found");
  });

  it("falls back to the status when the error body is not JSON", async () => {
    mockFetch(new Response("Internal Server Error", { status: 500 }));

    await expect(fetchBoard("board-1")).rejects.toThrow(
      "The server could not complete the request (500). Please try again."
    );
  });

  it("posts credentials to the login and signup endpoints", async () => {
    const fetchMock = mockFetch(
      jsonResponse({ username: "alice" }),
      jsonResponse({ username: "bob" }, 201)
    );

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

  it("reads the current user, signs out, and reads the selected board", async () => {
    const fetchMock = mockFetch(
      jsonResponse({ username: "alice" }),
      new Response(null, { status: 204 }),
      jsonResponse({ columns: [], cards: {} })
    );

    await expect(fetchCurrentUser()).resolves.toBe("alice");
    await signOut();
    await fetchBoard("board-1");

    expect(fetchMock.mock.calls.map(([url, init]) => [url, init?.method])).toEqual([
      ["/api/auth/me", undefined],
      ["/api/auth/logout", "POST"],
      ["/api/boards/board-1", undefined],
    ]);
  });

  it("reports the sign-in error from the API", async () => {
    mockFetch(jsonResponse({ detail: "Incorrect username or password." }, 401));

    await expect(signIn("alice", "wrong")).rejects.toThrow(
      "Incorrect username or password."
    );
  });

  it("lists, creates, renames, and deletes boards", async () => {
    const fetchMock = mockFetch(
      jsonResponse({ boards: [{ id: "board-1", title: "My board" }] }),
      jsonResponse({ id: "board-2", title: "Next" }, 201),
      jsonResponse({ id: "board-2", title: "Renamed" }),
      new Response(null, { status: 204 })
    );

    await expect(fetchBoards()).resolves.toEqual([
      { id: "board-1", title: "My board" },
    ]);
    await expect(createBoard("Next")).resolves.toEqual({
      id: "board-2",
      title: "Next",
    });
    await renameBoard("board-2", "Renamed");
    await deleteBoard("board-2");

    expect(
      fetchMock.mock.calls.map(([url, init]) => [url, init?.method, init?.body])
    ).toEqual([
      ["/api/boards", undefined, undefined],
      ["/api/boards", "POST", JSON.stringify({ title: "Next" })],
      ["/api/boards/board-2", "PATCH", JSON.stringify({ title: "Renamed" })],
      ["/api/boards/board-2", "DELETE", undefined],
    ]);
  });

  it("sends card and chat requests to the selected board", async () => {
    const fetchMock = mockFetch(
      jsonResponse({ id: "card-9", title: "Task", details: "" }, 201),
      jsonResponse({ message: "Done." }),
      jsonResponse({ messages: [] }),
      new Response(null, { status: 204 })
    );

    await createCard("board 2", "col-1", "Task", "");
    await sendAIChatMessage("board 2", "Add a task.");
    await fetchAIChatHistory("board 2");
    await clearAIChatHistory("board 2");

    expect(
      fetchMock.mock.calls.map(([url, init]) => [url, init?.method])
    ).toEqual([
      ["/api/boards/board%202/columns/col-1/cards", "POST"],
      ["/api/boards/board%202/ai/chat", "POST"],
      ["/api/boards/board%202/ai/chat", undefined],
      ["/api/boards/board%202/ai/chat/history", "DELETE"],
    ]);
  });

  it("explains when the server cannot be reached", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockRejectedValue(new TypeError("Failed to fetch"))
    );

    await expect(fetchBoards()).rejects.toThrow(
      "Could not reach the server. Check that the app is running and try again."
    );
  });

  it("passes the rate limit message through", async () => {
    mockFetch(
      jsonResponse(
        { detail: "Too many AI requests. Please wait 45 seconds and try again." },
        429
      )
    );

    await expect(sendAIChatMessage("board-1", "Hello")).rejects.toThrow(
      "Too many AI requests. Please wait 45 seconds and try again."
    );
  });
});
