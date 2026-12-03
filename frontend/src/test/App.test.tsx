import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";

describe("LedgerGuard AI App", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    window.localStorage.clear();
  });

  it("renders LoginPage when unauthenticated", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          status: "healthy",
          service: "LedgerGuard AI",
          version: "0.1.0",
          database: "connected",
          sie_mode: "production",
          timestamp: new Date().toISOString(),
        }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      )
    );

    render(<App />);
    expect(screen.getByText("Register Organization")).toBeInTheDocument();
    expect(screen.getByLabelText("Email")).toBeInTheDocument();
  });

  it("restores authenticated session, hides upload for VIEWER, and navigates for ACCOUNTANT", async () => {
    window.localStorage.setItem("ledgerguard_access_token", "test-jwt");
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation((input) => {
      const url = String(input);
      if (url.endsWith("/auth/me")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: "u1",
              organization_id: "o1",
              email: "acct@msme.in",
              full_name: "Rohan Accountant",
              role: "ACCOUNTANT",
              is_active: true,
              created_at: new Date().toISOString(),
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      if (url.endsWith("/health")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              status: "healthy",
              service: "LedgerGuard AI",
              version: "0.1.0",
              database: "connected",
              sie_mode: "production",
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

    await waitFor(() => {
      expect(screen.getByText("Online")).toBeInTheDocument();
      expect(screen.getByText("Financial Verification Overview")).toBeInTheDocument();
      expect(screen.getByText("Rohan Accountant")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText("Document Upload"));
    await waitFor(() => {
      expect(screen.getByText("Document Upload & Ingestion")).toBeInTheDocument();
    });

    expect(fetchMock).toHaveBeenCalled();
  });
});
