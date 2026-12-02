import { useCallback, useEffect, useState } from "react";
import { FileUp, UploadCloud } from "lucide-react";
import { ErrorBanner } from "../components/common/ErrorBanner";
import { LoadingState } from "../components/common/LoadingState";
import { StatusBadge } from "../components/common/StatusBadge";
import { api } from "../services/api";
import type { DocumentCategory, DocumentRecord } from "../types";
import { formatBytes, formatDateTime } from "../utils/format";

const CATEGORIES: { value: DocumentCategory; label: string }[] = [
  { value: "PO", label: "Purchase Order (PO)" },
  { value: "GRN", label: "Goods Receipt Note (GRN)" },
  { value: "INVOICE", label: "Supplier GST Invoice" },
];

export function DocumentUploadPage() {
  const [category, setCategory] = useState<DocumentCategory>("INVOICE");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadSuccess, setUploadSuccess] = useState<string | null>(null);

  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const fetchDocuments = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const data = await api.getDocuments();
      setDocuments(data);
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : "Failed to load documents");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void fetchDocuments();
  }, [fetchDocuments]);

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (!selectedFile) {
      setUploadError("Please select a file to upload.");
      return;
    }

    setUploading(true);
    setUploadError(null);
    setUploadSuccess(null);

    try {
      const created = await api.uploadDocument(category, selectedFile);
      setUploadSuccess(`Uploaded '${created.original_filename}' (${created.category})`);
      setSelectedFile(null);
      await fetchDocuments();
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Document upload failed");
    } finally {
      setUploading(false);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-900">Document Upload</h2>
        <p className="mt-1 text-sm text-slate-500">
          Upload Purchase Orders, Goods Receipt Notes, and Supplier GST Invoices (PDF, PNG, JPG, JPEG, XLSX).
        </p>
      </div>

      <form
        onSubmit={handleSubmit}
        className="rounded-xl border border-slate-200 bg-white p-6 space-y-4"
      >
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div>
            <label htmlFor="doc-category" className="block text-xs font-medium uppercase tracking-wider text-slate-600">
              Document Category
            </label>
            <select
              id="doc-category"
              value={category}
              onChange={(e) => setCategory(e.target.value as DocumentCategory)}
              className="mt-1.5 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-800 focus:border-blue-500 focus:outline-none"
            >
              {CATEGORIES.map((c) => (
                <option key={c.value} value={c.value}>
                  {c.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="doc-file" className="block text-xs font-medium uppercase tracking-wider text-slate-600">
              Select File (Max 10 MB)
            </label>
            <input
              id="doc-file"
              type="file"
              accept=".pdf,.png,.jpg,.jpeg,.xlsx"
              onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
              className="mt-1.5 block w-full text-sm text-slate-600 file:mr-3 file:rounded-lg file:border-0 file:bg-blue-50 file:px-3 file:py-2 file:text-xs file:font-semibold file:text-blue-700 hover:file:bg-blue-100"
            />
          </div>
        </div>

        {uploadError && <ErrorBanner message={uploadError} />}
        {uploadSuccess && (
          <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-800">
            {uploadSuccess}
          </div>
        )}

        <div className="flex items-center justify-end">
          <button
            type="submit"
            disabled={uploading}
            className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50 transition-colors"
          >
            <UploadCloud className="h-4 w-4" />
            {uploading ? "Uploading..." : "Upload Document"}
          </button>
        </div>
      </form>

      <div className="rounded-xl border border-slate-200 bg-white">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4">
          <div className="flex items-center gap-2">
            <FileUp className="h-4 w-4 text-blue-600" />
            <h3 className="text-sm font-semibold text-slate-900">Uploaded Documents</h3>
          </div>
          <span className="text-xs text-slate-500">{documents.length} total</span>
        </div>

        {loading ? (
          <LoadingState label="Loading uploaded documents..." />
        ) : loadError ? (
          <div className="p-4">
            <ErrorBanner message={loadError} onRetry={fetchDocuments} />
          </div>
        ) : documents.length === 0 ? (
          <p className="py-10 text-center text-sm text-slate-400">
            No documents uploaded yet.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-5 py-3 font-medium">Filename</th>
                  <th className="px-5 py-3 font-medium">Category</th>
                  <th className="px-5 py-3 font-medium">Size</th>
                  <th className="px-5 py-3 font-medium">Extraction</th>
                  <th className="px-5 py-3 font-medium">Uploaded</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {documents.map((doc) => (
                  <tr key={doc.id} className="hover:bg-slate-50">
                    <td className="px-5 py-3 font-medium text-slate-800">{doc.original_filename}</td>
                    <td className="px-5 py-3">
                      <StatusBadge value={doc.category} />
                    </td>
                    <td className="px-5 py-3 text-slate-600">{formatBytes(doc.file_size_bytes)}</td>
                    <td className="px-5 py-3">
                      <StatusBadge value={doc.extraction_status} />
                    </td>
                    <td className="px-5 py-3 text-slate-500">{formatDateTime(doc.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
