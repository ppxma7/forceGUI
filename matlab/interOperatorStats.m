% Inter-operator agreement for forceGUI results.
%
% Expects the combined CSVs from combineMatFileResults in this layout:
%
%   interoperator_tests/
%       A/matlab/combined_MCON_*.csv   combined_RAMP_*.csv   combined_TRAP_*.csv
%       A/python/...
%       B/matlab/...
%       B/python/...
%
% (any operator / program folder names work; a program folder without
% combined_*.csv files is ignored). Rows are paired by Code.
%
% Comparisons made, for each mode (RAMP, MCON, TRAP) separately: every
% pair of operators, within each program they both have results for.
% (MATLAB vs Python was checked separately with Redo: identical results.)
%
% For every metric it reports:
%   Mean1/SD1, Mean2/SD2  - each side's mean and SD across files
%   Bias                  - mean of (side 2 - side 1)
%   LoA_Lower/LoA_Upper   - Bland-Altman 95% limits of agreement (bias +/- 1.96 SD)
%   Bias_pct              - bias as % of the overall mean
%   ICC, ICC_CI_Lower/Upper - ICC(A,1): two-way, absolute agreement, single
%                           measure (= Shrout & Fleiss ICC(2,1)), with 95% CI
%   ICC_Rating            - Koo & Li (2016): <0.5 poor, 0.5-0.75 moderate,
%                           0.75-0.9 good, >0.9 excellent (rated on the ICC itself;
%                           judging by the CI lower bound instead is stricter)
%   CVw_pct               - within-pair coefficient of variation (RMS method);
%                           blank for metrics that can be zero or negative (e.g. Lag)
%   Pct_Identical         - % of files where both sides gave the same value
%
% Outputs (in interoperator_tests/stats_output_<timestamp>/):
%   agreement_stats.csv   - all of the above, one row per mode/comparison/metric
%   BA_<mode>_<comparison>.png - Bland-Altman plot for every metric
%
% MA
clear variables
close all
clc

modes     = {'RAMP','MCON','TRAP'};
savePlots = true;

%% folder
rootFolder = fullfile(fileparts(mfilename('fullpath')), '..', 'interoperator_tests');
if ~isfolder(rootFolder)
    rootFolder = uigetdir(pwd, 'Select the interoperator_tests folder');
    if rootFolder == 0
        error('No folder selected. Exiting.');
    end
end

operators = listSubfolders(rootFolder);
operators = operators(~startsWith(operators, 'stats_output'));
if isempty(operators)
    error('No operator folders found in %s', rootFolder);
end

%% load every CSV: data.(op).(prog).(mode) = table
data = struct();
for o = 1:numel(operators)
    op = operators{o};
    programs = listSubfolders(fullfile(rootFolder, op));
    for p = 1:numel(programs)
        prog = programs{p};
        for m = 1:numel(modes)
            T = loadCombined(fullfile(rootFolder, op, prog), modes{m});
            if ~isempty(T)
                data.(matlab.lang.makeValidName(op)).(matlab.lang.makeValidName(prog)).(modes{m}) = T;
                fprintf('Loaded %s / %s / %s: %d rows\n', op, prog, modes{m}, height(T));
            end
        end
    end
end

%% which comparisons?  each entry: {op1, prog1, op2, prog2, type}
comparisons = {};
ops = fieldnames(data);

% inter-operator: same program, different operators
for i = 1:numel(ops)
    for j = i+1:numel(ops)
        progs = intersect(fieldnames(data.(ops{i})), fieldnames(data.(ops{j})));
        for p = 1:numel(progs)
            comparisons(end+1,:) = {ops{i}, progs{p}, ops{j}, progs{p}, 'InterOperator'}; %#ok<SAGROW>
        end
    end
end

if numel(ops) < 2
    error('Only one operator has results (%s). Need at least two to compare.', strjoin(ops, ', '));
end
if isempty(comparisons)
    error('The operators have no program folder with results in common.');
end

%% run them
outFolder = fullfile(rootFolder, ['stats_output_' char(datetime('now','Format','yyyyMMdd_HHmmss'))]);
if savePlots
    mkdir(outFolder);
end

allStats = {};
for c = 1:size(comparisons,1)
    [op1, prog1, op2, prog2, type] = comparisons{c,:};
    label1 = [op1 '_' prog1];
    label2 = [op2 '_' prog2];

    for m = 1:numel(modes)
        mode = modes{m};
        if ~isfield(data.(op1).(prog1), mode) || ~isfield(data.(op2).(prog2), mode)
            continue
        end
        T1 = data.(op1).(prog1).(mode);
        T2 = data.(op2).(prog2).(mode);

        [S, X, Y, metricNames] = compareTables(T1, T2, label1, label2);
        if isempty(S), continue, end

        S = addvars(S, repmat(string(mode), height(S), 1), ...
            repmat(string(type), height(S), 1), ...
            repmat(string([label2 ' vs ' label1]), height(S), 1), ...
            'Before', 1, 'NewVariableNames', {'Mode','Type','Comparison'});
        allStats{end+1} = S; %#ok<SAGROW>

        fprintf('\n===== %s  |  %s  |  %s minus %s  (n = %d files) =====\n', ...
            mode, type, label2, label1, size(X,1));
        disp(S(:, {'Metric','Mean1','Mean2','Bias','LoA_Lower','LoA_Upper', ...
            'ICC','ICC_CI_Lower','ICC_CI_Upper','ICC_Rating','CVw_pct','Pct_Identical'}));

        fig = plotBlandAltman(X, Y, metricNames, ...
            sprintf('%s: %s minus %s', mode, label2, label1));
        if savePlots
            pngName = sprintf('BA_%s_%s_vs_%s.png', mode, label2, label1);
            exportgraphics(fig, fullfile(outFolder, pngName), 'Resolution', 150);
        end
    end
end

%% save
if ~isempty(allStats) && savePlots
    results = vertcat(allStats{:});
    outPath = fullfile(outFolder, 'agreement_stats.csv');
    writetable(results, outPath);
    fprintf('\nSaved: %s\n', outPath);
end


%% ======================================================================
%  local functions
%  ======================================================================

function names = listSubfolders(folder)
d = dir(folder);
d = d([d.isdir] & ~startsWith({d.name}, '.'));
names = {d.name};
end

function T = loadCombined(folder, mode)
% newest combined_<mode>_*.csv in the folder, or [] if none
f = dir(fullfile(folder, sprintf('combined_%s_*.csv', mode)));
T = [];
if isempty(f), return, end
if numel(f) > 1
    [~, idx] = sort({f.name});   % timestamped names sort by date
    f = f(idx);
    warning('%d %s files in %s, using the newest: %s', numel(f), mode, folder, f(end).name);
end
T = readtable(fullfile(folder, f(end).name), 'TextType', 'string', ...
    'VariableNamingRule', 'preserve');
end

function [S, X, Y, metricNames] = compareTables(T1, T2, label1, label2)
% pair rows by Code, then compute agreement stats for every numeric metric
[codes, i1, i2] = intersect(T1.Code, T2.Code, 'stable');
only1 = setdiff(T1.Code, T2.Code);
only2 = setdiff(T2.Code, T1.Code);
if ~isempty(only1)
    warning('%d code(s) only in %s: %s', numel(only1), label1, strjoin(only1, ', '));
end
if ~isempty(only2)
    warning('%d code(s) only in %s: %s', numel(only2), label2, strjoin(only2, ', '));
end

S = []; X = []; Y = [];
metricNames = intersect(T1.Properties.VariableNames, T2.Properties.VariableNames, 'stable');
metricNames = metricNames(~strcmp(metricNames, 'Code'));
isNum = cellfun(@(v) isnumeric(T1.(v)) && isnumeric(T2.(v)), metricNames);
metricNames = metricNames(isNum);
if isempty(codes) || isempty(metricNames), return, end

X = T1{i1, metricNames};
Y = T2{i2, metricNames};

nM = numel(metricNames);
rows = cell(nM, 1);
for k = 1:nM
    rows{k} = agreementStats(X(:,k), Y(:,k));
end
S = struct2table(vertcat(rows{:}));
S = addvars(S, string(metricNames(:)), 'Before', 1, 'NewVariableNames', 'Metric');
end

function s = agreementStats(x, y)
ok = ~isnan(x) & ~isnan(y);
x = x(ok); y = y(ok);
n = numel(x);

d    = y - x;
mn   = (x + y) / 2;
bias = mean(d);
sdd  = std(d);

s.N        = n;
s.Mean1    = mean(x);
s.SD1      = std(x);
s.Mean2    = mean(y);
s.SD2      = std(y);
s.Bias     = bias;
s.SD_Diff  = sdd;
s.LoA_Lower = bias - 1.96*sdd;
s.LoA_Upper = bias + 1.96*sdd;
s.Bias_pct = 100 * bias / mean(mn);

[s.ICC, s.ICC_CI_Lower, s.ICC_CI_Upper] = iccA1([x y]);
s.ICC_Rating = iccRating(s.ICC);

% within-pair CV (root-mean-square method), only for strictly positive metrics
if all(mn > 0)
    s.CVw_pct = 100 * sqrt(mean(((abs(d)/sqrt(2)) ./ mn).^2));
else
    s.CVw_pct = NaN;
end

tol = 1e-9 * max(1, max(abs([x; y])));
s.Pct_Identical = 100 * mean(abs(d) <= tol);
end

function [icc, lo, hi] = iccA1(Y)
% ICC(A,1), McGraw & Wong (1996) case 2A, = Shrout & Fleiss ICC(2,1).
% Y is n files x k raters. 95% CI from McGraw & Wong.
[n, k] = size(Y);
icc = NaN; lo = NaN; hi = NaN;
if n < 3, return, end

gm  = mean(Y(:));
SSR = k * sum((mean(Y,2) - gm).^2);   % between files
SSC = n * sum((mean(Y,1) - gm).^2);   % between raters
SST = sum((Y(:) - gm).^2);
SSE = SST - SSR - SSC;

MSR = SSR / (n-1);
MSC = SSC / (k-1);
MSE = SSE / ((n-1)*(k-1));

% both raters gave identical values for every file
if MSE <= eps(MSR) && MSC <= eps(MSR)
    icc = 1; lo = 1; hi = 1;
    return
end

icc = (MSR - MSE) / (MSR + (k-1)*MSE + k/n*(MSC - MSE));

a = k*icc / (n*(1-icc));
b = 1 + k*icc*(n-1) / (n*(1-icc));
v = (a*MSC + b*MSE)^2 / ((a*MSC)^2/(k-1) + (b*MSE)^2/((n-1)*(k-1)));
Fu = finv(0.975, n-1, v);
Fl = finv(0.975, v, n-1);
lo = n*(MSR - Fu*MSE) / (Fu*(k*MSC + (k*n - k - n)*MSE) + n*MSR);
hi = n*(Fl*MSR - MSE) / (k*MSC + (k*n - k - n)*MSE + n*Fl*MSR);
end

function r = iccRating(icc)
% Koo & Li (2016)
if isnan(icc),      r = "n/a";
elseif icc < 0.5,   r = "poor";
elseif icc < 0.75,  r = "moderate";
elseif icc < 0.9,   r = "good";
else,               r = "excellent";
end
end

function fig = plotBlandAltman(X, Y, metricNames, figTitle)
nM = numel(metricNames);
fig = figure('Color', 'w', 'Name', figTitle, 'Position', [50 50 1400 900]);
tl = tiledlayout(fig, 'flow', 'TileSpacing', 'compact', 'Padding', 'compact');
title(tl, figTitle, 'Interpreter', 'none');
xlabel(tl, 'Mean of the two');
ylabel(tl, 'Difference (2 - 1)');

for k = 1:nM
    ax = nexttile(tl);
    x = X(:,k); y = Y(:,k);
    ok = ~isnan(x) & ~isnan(y);
    mn = (x(ok) + y(ok)) / 2;
    d  = y(ok) - x(ok);
    bias = mean(d); sdd = std(d);

    scatter(ax, mn, d, 18, 'filled', 'MarkerFaceAlpha', 0.6);
    hold(ax, 'on');
    yline(ax, bias, '-', 'Color', [0.2 0.2 0.2], 'LineWidth', 1);
    yline(ax, bias + 1.96*sdd, '--', 'Color', [0.8 0.2 0.2]);
    yline(ax, bias - 1.96*sdd, '--', 'Color', [0.8 0.2 0.2]);
    yline(ax, 0, ':', 'Color', [0.6 0.6 0.6]);
    hold(ax, 'off');
    title(ax, metricNames{k}, 'Interpreter', 'none', 'FontSize', 9);
    ax.FontSize = 8;
    ax.Toolbar.Visible = 'off';   % keeps the toolbar out of the saved PNG
    box(ax, 'on');
end
end
