package main

import (
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func TestCapturedVectorsRequireMatchingPhysicalIndexAndDocumentContract(t *testing.T) {
	id := "sha256:" + strings.Repeat("a", 64)
	prompt := "sha256:" + strings.Repeat("b", 64)
	hits, writes := 0, 0
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		hits++
		switch r.URL.Path {
		case "/aliases":
			fmt.Fprint(w, `{"result":{"aliases":[{"alias_name":"current","collection_name":"physical"}]}}`)
		case "/collections/physical":
			fmt.Fprintf(w, `{"result":{"config":{"params":{"vectors":{"text_dense":{"size":2}}},"metadata":{"local_inference_vectors_v1":{"text_dense":{"id":%q,"document_prompt_hash":%q,"dimensions":2}}}}}}`, id, prompt)
		case "/collections/physical/points":
			var body struct {
				Points []struct{ Payload map[string]any }
			}
			if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
				t.Error(err)
			}
			ids := body.Points[0].Payload["embedding_contract_id"].([]any)
			if len(ids) != 1 || ids[0] != id || r.Method != "PUT" {
				t.Error("unexpected verified projection")
			}
			writes++
		default:
			t.Errorf("unexpected request %s", r.URL)
			w.WriteHeader(404)
		}
	}))
	defer server.Close()
	a := app{cfg: config{QdrantColl: "current", QdrantURL: server.URL}, client: server.Client()}
	source := map[string]any{"vectors": map[string]any{"text_dense": []float32{1, 0}}}
	observed := map[string]any{}
	copyCaptureVectors(observed, source)
	a.projectCaptureVectors(context.Background(), "synthetic", observed)
	if hits != 0 || a.vectorWriteErrors.Load() != 1 || observed["vectors"] == nil {
		t.Fatal("unverified capture projection contacted Qdrant or lost the raw observation")
	}
	contract := map[string]any{"schema_version": 1, "id": id, "dimensions": 2, "input_prompt_hash": prompt}
	source["embedding_contracts"] = map[string]any{"text_dense": contract}
	copyCaptureVectors(observed, source)
	a.projectCaptureVectors(context.Background(), "synthetic", observed)
	if writes != 1 || a.vectorWriteErrors.Load() != 1 {
		t.Fatal("verified projection failed")
	}
	contract["id"] = "sha256:" + strings.Repeat("c", 64)
	a.projectCaptureVectors(context.Background(), "synthetic", observed)
	contract["id"] = id
	contract["input_prompt_hash"] = "sha256:" + strings.Repeat("d", 64)
	a.projectCaptureVectors(context.Background(), "synthetic", observed)
	if writes != 1 || a.vectorWriteErrors.Load() != 3 {
		t.Fatal("same-width model or prompt mismatch was permitted")
	}
}
