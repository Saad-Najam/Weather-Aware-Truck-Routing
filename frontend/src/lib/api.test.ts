import { afterEach, describe, expect, it, vi } from "vitest";
import { geocode } from "./api";

const reply = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
const photon = {
  features: [{ geometry: { coordinates: [-96.8, 32.78] }, properties: { name: "Dallas", state: "Texas", country: "United States" } }],
};

afterEach(() => vi.unstubAllGlobals());

describe("geocode", () => {
  it("uses the API when it answers", async () => {
    const f = vi.fn().mockResolvedValue(reply({ results: [{ label: "A", lat: 1, lng: 2 }] }));
    vi.stubGlobal("fetch", f);
    expect(await geocode("a")).toEqual([{ label: "A", lat: 1, lng: 2 }]);
    expect(f).toHaveBeenCalledTimes(1);
  });

  it("falls back to Photon when the API returns 502", async () => {
    const f = vi.fn().mockResolvedValueOnce(reply({ error: "down" }, 502)).mockResolvedValueOnce(reply(photon));
    vi.stubGlobal("fetch", f);
    expect(await geocode("Dallas")).toEqual([{ label: "Dallas, Texas, United States", lat: 32.78, lng: -96.8 }]);
    expect(f.mock.calls[1][0]).toContain("photon.komoot.io");
  });

  it("asks Photon when the API finds nothing", async () => {
    const f = vi.fn().mockResolvedValueOnce(reply({ results: [] })).mockResolvedValueOnce(reply(photon));
    vi.stubGlobal("fetch", f);
    expect(await geocode("350 5th Ave")).toHaveLength(1);
  });

  it("keeps an empty answer if Photon is also unreachable", async () => {
    const f = vi.fn().mockResolvedValueOnce(reply({ results: [] })).mockRejectedValueOnce(new TypeError("offline"));
    vi.stubGlobal("fetch", f);
    expect(await geocode("zzzz")).toEqual([]);
  });

  it("reports an error when both fail", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(reply({}, 502)));
    await expect(geocode("Dallas")).rejects.toThrow("temporarily unavailable");
  });
});
