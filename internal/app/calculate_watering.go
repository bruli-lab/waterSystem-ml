package app

import (
	"context"
	"time"

	"github.com/bruli-lab/go-core/cqs"
	"github.com/bruli-lab/go-core/event"
	"github.com/google/uuid"

	"github.com/bruli-lab/watersystem-ml/internal/domain/ml"
)

const CalculateWateringEventName = "CalculateWatering"

type CalculateWateringCommand struct{}

func (c CalculateWateringCommand) Name() string {
	return CalculateWateringEventName
}

type CalculateWatering struct {
	predictionRepo    PredictionRepository
	soilMeasureRepo   SoilMeasureRepository
	humidityRefRepo   HumidityReferenceRepository
	executionRepo     ExecutionRepository
	predictionLogRepo PredictionLogRepository
	statusRepo        StatusRepository
	forecastRepo      ForecastRepository
	now               func() time.Time
}

func (c *CalculateWatering) Handle(ctx context.Context, cmd cqs.Command) ([]event.Event, error) {
	if _, ok := cmd.(CalculateWateringCommand); !ok {
		return nil, cqs.NewInvalidCommandError(CalculateWateringEventName, cmd.Name())
	}
	cw, err := c.calculate(ctx)
	if err != nil {
		return nil, err
	}
	return cw.Events(), nil
}

func (c *CalculateWatering) calculate(ctx context.Context) (*ml.CalculatedWatering, error) {
	st, err := c.statusRepo.GetStatus(ctx)
	if err != nil {
		return nil, err
	}
	exec, err := c.executionRepo.GetLastExecution(ctx)
	if err != nil {
		return nil, err
	}
	measures, err := c.soilMeasureRepo.Get(ctx)
	if err != nil {
		return nil, err
	}
	pendingPredictionLogs, err := c.predictionLogRepo.GetPendingValidationZones(ctx)
	if err != nil {
		return nil, err
	}
	zoneHum, zoneHumMap, err := c.zonesHumidity(ctx, measures)
	if err != nil {
		return nil, err
	}

	cw := ml.NewCalculatedWatering(
		st.Raining(), st.Active(), c.now, exec, zoneHum, pendingPredictionLogs, c.ambientTemperature(ctx, st),
	)
	if cw.Calculated() {
		return cw, nil
	}

	failure := "no prediction returned for the zone"
	predictions, err := c.predictionRepo.Get(ctx)
	if err != nil {
		failure = err.Error()
	}
	for i := range predictions {
		zh, ok := zoneHumMap[predictions[i].Zone()]
		if !ok {
			continue
		}
		cw.FromPrediction(&predictions[i], zh)
	}
	for _, zone := range cw.PendingPredictionZones() {
		cw.FromPrediction(ml.NewFailedPrediction(uuid.New(), zone, failure), zoneHumMap[zone])
	}
	return cw, nil
}

func (c *CalculateWatering) ambientTemperature(ctx context.Context, st *ml.Status) ml.AmbientTemperature {
	sensor := st.Temperature()
	forecast, err := c.forecastRepo.TemperatureAt(ctx, c.now())
	if err != nil {
		forecast = nil
	}
	return ml.NewAmbientTemperature(forecast, &sensor)
}

func (c *CalculateWatering) zonesHumidity(
	ctx context.Context,
	measures []ml.SoilMeasure,
) ([]*ml.ZoneHumidity, map[string]*ml.ZoneHumidity, error) {
	zones, err := c.humidityRefRepo.Zones(ctx)
	if err != nil {
		return nil, nil, err
	}
	measureByZone := make(map[string]ml.SoilMeasure, len(measures))
	for _, measure := range measures {
		measureByZone[measure.Zone()] = measure
	}

	zoneHumMap := make(map[string]*ml.ZoneHumidity, len(zones))
	zoneHum := make([]*ml.ZoneHumidity, 0, len(zones))
	for _, zone := range zones {
		ref, err := c.humidityRefRepo.GetByZone(ctx, zone)
		if err != nil {
			return nil, nil, err
		}
		hum := ml.NewUnmeasuredZoneHumidity(zone, ref)
		if measure, ok := measureByZone[zone]; ok {
			hum = ml.NewZoneHumidity(zone, measure.Humidity(), ref)
		}
		zoneHum = append(zoneHum, hum)
		zoneHumMap[zone] = hum
	}
	return zoneHum, zoneHumMap, nil
}

func NewCalculateWatering(
	predictionRepo PredictionRepository,
	soilMeasureRepo SoilMeasureRepository,
	humidityRefRepo HumidityReferenceRepository,
	executionRepo ExecutionRepository,
	predictionLogRepo PredictionLogRepository,
	statusRepo StatusRepository,
	forecastRepo ForecastRepository,
	now func() time.Time,
) *CalculateWatering {
	return &CalculateWatering{
		predictionRepo:    predictionRepo,
		soilMeasureRepo:   soilMeasureRepo,
		humidityRefRepo:   humidityRefRepo,
		executionRepo:     executionRepo,
		predictionLogRepo: predictionLogRepo,
		statusRepo:        statusRepo,
		forecastRepo:      forecastRepo,
		now:               now,
	}
}
