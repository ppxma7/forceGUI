function [plateauWave, found] = extractUnfilteredPlateau(unfiltered, filtered, plateau, fallback)
% EXTRACTUNFILTEREDPLATEAU The plateau cut from the force BEFORE the low-pass filter.
% (Python: unfiltered_plateau in forcegui/spectral.py)
%
% The spectral bands go up to 30 Hz, but the plateau used for the other
% metrics (forcewave) has already been low-pass filtered (20 Hz by default),
% which would remove most of the 15-30 Hz band. So the PSD uses the same
% plateau samples taken from the unfiltered (calibrated, baseline-corrected)
% force instead.
%
% unfiltered  the whole unfiltered trace (app.Perf, or app.Data(ii).Force for TRAP_multi)
% filtered    the whole filtered trace it must match (app.PerfFilt / app.Data(ii).ForceFilt)
% plateau     [first last] plateau samples (Segments.Plateau)
% fallback    what to use if the unfiltered plateau can't be found (app.forcewave)
%
% Returns the plateau and found = true, or the fallback and found = false.
% The fallback is used for fullstate files saved before Perf was exported,
% or if the unfiltered trace doesn't line up with the filtered one.

plateauWave = fallback;
found = false;

if isempty(unfiltered) || isempty(filtered) || numel(plateau) < 2
    return;
end

% must be one signal, the same length as the filtered trace
if ~isvector(unfiltered) || numel(unfiltered) ~= numel(filtered)
    return;
end

first = plateau(1);
last  = plateau(2);
if first < 1 || last > numel(unfiltered) || last <= first
    return;
end

% double: some recordings are saved as single precision, which is not
% accurate enough for the PSD (the filtered trace is already double)
plateauWave = double(unfiltered(first:last));
found = true;

end
