
%% Compute Approximate Entropy (ApEn) and Sample Entropy (SampEn)
% 4 seperate functions required (in this folder, so it must be on the MATLAB path)

m = 2;  % Embedding dimension
r = 0.1; % Tolerance (0.1 * std of signal as per Pethick and Mauger)

% Compute entropy for filtered and unfilterd data
[ApEn_selected, SampEn_selected, ApEn_filtered, SampEn_filtered] = calc_entropy_multiple(selected_force, selected_segments{1,3}, m, r);

% Display results - this may take a while 
% Eventually build into normal outputs
disp(['Approximate Entropy (UNfiltered): ', num2str(ApEn_selected)]);
disp(['Sample Entropy (UNfiltered): ', num2str(SampEn_selected)]);
disp(['Approximate Entropy (filtered): ', num2str(ApEn_filtered)]);
disp(['Sample Entropy (filtered): ', num2str(SampEn_filtered)]);


