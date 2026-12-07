function metrics = computeMetrics(forcewave, targetwave, extra)

if nargin<3
    extra = [];
end

% Cross-correlation lag, on mean-removed signals. Without removing the
% mean, the mean x mean term adds a triangle peaking at zero lag that
% swamps the real lag whenever there is a force offset.
[cross_corr, lags] = xcorr(targetwave - mean(targetwave), forcewave - mean(forcewave));
[~, max_index] = max(abs(cross_corr));
metrics.lag = lags(max_index);

% Correlation coefficient
metrics.corr = corr(targetwave(:), forcewave(:));

% Absolute error
err = abs(forcewave - targetwave);

% AUC
metrics.AUC = trapz(err);

% Normalised AUC
metrics.normAUC = metrics.AUC / length(targetwave);

% Store error signal too (useful for plotting)
metrics.errorSignal = err;

if ~isempty(extra)
    % Extract plateau indices
    idx1 = extra.segment(1);
    idx2 = extra.segment(2);

    % Extract raw L/R
    L = extra.LeftRaw(idx1:idx2);
    R = extra.RightRaw(idx1:idx2);

    % Filter them (same cutoff as GUI)
    cutoff = extra.cutoff;
    fs     = extra.fs;

    Lf = lpbutter(L, cutoff, fs);
    Rf = lpbutter(R, cutoff, fs);

    % Cross-correlation of the mean-removed traces (removes the zero-lag bias)
    [xc, lags] = xcorr(Lf - mean(Lf), Rf - mean(Rf));
    [~, iMax]  = max(abs(xc));

    metrics.LRlag  = lags(iMax);
    metrics.LRcorr = corr(Lf(:), Rf(:));
end


end