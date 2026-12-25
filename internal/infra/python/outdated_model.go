package python

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"time"

	"go.opentelemetry.io/otel/codes"
	"go.opentelemetry.io/otel/trace"
)

const outdatedModelsFile = "python/outdated_models.py"

var errMissingOutdatedField = errors.New("missing outdated field")

type OutdatedModelChecker struct {
	timeout    time.Duration
	tracer     trace.Tracer
	pythonPath string
}

func (o OutdatedModelChecker) IsOutdated(ctx context.Context, zone string) (bool, error) {
	ctx, span := o.tracer.Start(ctx, "OutdatedModelChecker.IsOutdated")
	defer span.End()
	output, err := runCommand(ctx, o.timeout, o.pythonPath, outdatedModelsFile, "--zone", zone)
	if err != nil {
		err = fmt.Errorf("error checking outdated model for %q: %w", zone, err)
		span.RecordError(err)
		span.SetStatus(codes.Error, err.Error())
		return false, err
	}
	outdated, err := parseOutdatedModel(output)
	if err != nil {
		span.RecordError(err)
		span.SetStatus(codes.Error, err.Error())
		return false, err
	}
	span.SetStatus(codes.Ok, "OK")
	return outdated, nil
}

func parseOutdatedModel(output string) (bool, error) {
	var result struct {
		Outdated *bool `json:"outdated"`
	}
	if err := json.Unmarshal([]byte(output), &result); err != nil {
		return false, fmt.Errorf("error parsing outdated model JSON: %w; output=%q", err, output)
	}
	if result.Outdated == nil {
		return false, fmt.Errorf("error parsing outdated model JSON: %w; output=%q", errMissingOutdatedField, output)
	}
	return *result.Outdated, nil
}

func NewOutdatedModelChecker(timeout time.Duration, pythonPath string, tracer trace.Tracer) *OutdatedModelChecker {
	return &OutdatedModelChecker{timeout: timeout, tracer: tracer, pythonPath: pythonPath}
}
