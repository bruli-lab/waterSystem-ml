package python

import (
	"testing"

	"github.com/stretchr/testify/require"
)

func TestParseOutdatedModel(t *testing.T) {
	t.Parallel()

	tests := []struct {
		name, output string
		expected     bool
		expectErr    bool
	}{
		{
			name:     "with an outdated zone, then it returns true",
			output:   `{"zone": "Bonsai big", "outdated": true}`,
			expected: true,
		},
		{
			name:   "with an up to date zone, then it returns false",
			output: `{"zone": "Bonsai big", "outdated": false}`,
		},
		{
			name:      "with an output that is not JSON, then it returns an error",
			output:    "not json",
			expectErr: true,
		},
		{
			name:      "with a missing outdated field, then it returns an error",
			output:    `{"zone": "Bonsai big"}`,
			expectErr: true,
		},
	}
	for _, tt := range tests {
		t.Run(`Given an outdated_models.py output,
		when it is parsed `+tt.name, func(t *testing.T) {
			t.Parallel()
			outdated, err := parseOutdatedModel(tt.output)
			require.Equal(t, tt.expectErr, err != nil)
			require.Equal(t, tt.expected, outdated)
		})
	}
}
