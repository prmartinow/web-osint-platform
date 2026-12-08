package main

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"regexp"
	"sort"
)

var contractDigest = regexp.MustCompile("^sha256:[0-9a-f]{64}$")

func copyCaptureVectors(observed, input map[string]any) {
	if input["vectors"] == nil {
		return
	}
	for _, field := range []string{"vectors", "embedding_contract", "embedding_contracts"} {
		if value := input[field]; value != nil {
			observed[field] = value
		}
	}
}

type capturedContract struct {
	Version int    `json:"schema_version"`
	ID      string `json:"id"`
	Prompt  string `json:"input_prompt_hash"`
	Width   int    `json:"dimensions"`
}

// Vector projection is optional. Canonical capture, keyword search and the
// independently verified embedding worker can proceed after a rejected vector.
func (a *app) projectCaptureVectors(ctx context.Context, evidenceID string, observed map[string]any) {
	if err := a.upsertQdrantIfVector(ctx, evidenceID, observed); err != nil {
		a.vectorWriteErrors.Add(1)
	}
}

func (a *app) fetchQdrantConfig(ctx context.Context, endpoint string, dest any) error {
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, endpoint, nil)
	if err != nil {
		return err
	}
	resp, err := a.client.Do(req)
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return fmt.Errorf("Qdrant metadata status %d", resp.StatusCode)
	}
	return json.NewDecoder(io.LimitReader(resp.Body, 4<<20)).Decode(dest)
}

func (a *app) vectorDestination(ctx context.Context, observed map[string]any, vectors map[string][]float32) (string, []string, error) {
	perVector, _ := observed["embedding_contracts"].(map[string]any)
	contracts := make(map[string]capturedContract, len(vectors))
	for name, vec := range vectors {
		raw := observed["embedding_contract"]
		if perVector != nil {
			raw = perVector[name]
		}
		var contract capturedContract
		b, err := json.Marshal(raw)
		if err != nil || json.Unmarshal(b, &contract) != nil || contract.Version != 1 ||
			!contractDigest.MatchString(contract.ID) || !contractDigest.MatchString(contract.Prompt) || contract.Width != len(vec) {
			return "", nil, fmt.Errorf("missing or invalid document contract for %s", name)
		}
		contracts[name] = contract
	}
	var aliases struct {
		Result struct {
			Aliases []struct {
				Name       string `json:"alias_name"`
				Collection string `json:"collection_name"`
			} `json:"aliases"`
		} `json:"result"`
	}
	if err := a.fetchQdrantConfig(ctx, a.cfg.QdrantURL+"/aliases", &aliases); err != nil {
		return "", nil, err
	}
	name := a.cfg.QdrantColl
	for _, alias := range aliases.Result.Aliases {
		if alias.Name == name {
			name = alias.Collection
			break
		}
	}
	endpoint := a.cfg.QdrantURL + "/collections/" + url.PathEscape(name)
	var collection struct {
		Result struct {
			Config struct {
				Metadata struct {
					Pins map[string]struct {
						ID     string `json:"id"`
						Prompt string `json:"document_prompt_hash"`
						Width  int    `json:"dimensions"`
					} `json:"local_inference_vectors_v1"`
				} `json:"metadata"`
				Params struct {
					Vectors map[string]struct {
						Size int `json:"size"`
					} `json:"vectors"`
				} `json:"params"`
			} `json:"config"`
		} `json:"result"`
	}
	if err := a.fetchQdrantConfig(ctx, endpoint, &collection); err != nil {
		return "", nil, err
	}
	conf := collection.Result.Config
	ids := make(map[string]bool)
	for vector, supplied := range contracts {
		pin := conf.Metadata.Pins[vector]
		if pin.ID != supplied.ID || pin.Prompt != supplied.Prompt || pin.Width != supplied.Width ||
			conf.Params.Vectors[vector].Size != supplied.Width {
			return "", nil, fmt.Errorf("incompatible contract for %s", vector)
		}
		ids[pin.ID] = true
	}
	result := make([]string, 0, len(ids))
	for id := range ids {
		result = append(result, id)
	}
	sort.Strings(result)
	return endpoint, result, nil
}
