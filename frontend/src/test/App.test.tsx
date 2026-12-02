import { render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import App from "../App";

describe("LedgerGuard AI App", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders sidebar navigation and connects to backend health and dashboard endpoints", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.endsWith("/health")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              status: "healthy",
              service: "LedgerGuard AI",
              version: "0.1.0",
              database: "connected",
              sie_mode: "mock",
              timestamp: new Date().toISOString(),
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      if (url.endsWith("/dashboard/summary")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              total_invoices_processed: 4,
              pending_approvals: 2,
              verified_transactions: 2,
              flagged_transactions: 2,
              financial_discrepancy_amount: "1250.00",
              recent_activity: [],
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      return Promise.resolve(new Response("[]", { status: 200 }));
    });

    render(<App />);

    expect(screen.getByText("LedgerGuard AI")).toBeInTheDocument();
    expect(screen.getByText("Document Upload")).toBeInTheDocument();
    expect(screen.getByText("Approval Center")).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText("Online")).toBeInTheDocument();
      expect(screen.getByText("Financial Verification Overview")).toBeInTheDocument();
    });

    expect(fetchMock).toHaveBeenCalled();
  });
});
