package app

import "context"

type OutdatedModelChecker interface {
	IsOutdated(ctx context.Context, zone string) (bool, error)
}
