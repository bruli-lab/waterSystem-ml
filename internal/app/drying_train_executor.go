package app

import "context"

type DryingTrainExecutor interface {
	Run(ctx context.Context, zone string, ifStale bool) error
}
