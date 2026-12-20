import { afterEach, vi } from "vitest";
import { fetchBoard } from "@/lib/api";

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
});
