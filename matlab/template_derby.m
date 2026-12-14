function template = template_derby()

template.type = "derby";

A = forceAliases();

% template.fields = struct( ...
%     'Force',  {{'FORCE','Force'}}, ...
%     'Target', {{}} ...
%     );

template.fields = struct( ...
    'Force',  {A.Force}, ...
    'Target', {{}} ...
);


template.fallbacks = struct( ...
    'Force',  @(S) extractDerbyForce(S), ...
    'Target', @(S) [], ...
    'fs',     @(S) 2048, ...
    'Time',   @(S) [] ...
    );

template.scaling = struct();   % no scaling

template.special = struct( ...
    'RawForce', true ...
    );

end

function f = extractDerbyForce(S)
likelyChannel = 66;
backupChannel = [];
if isfield(S, 'Description')
    backupChannel = find(contains(S.Description, 'AUX'));
end

if isfield(S, 'Data')
    if iscell(S.Data)
        dataMat = S.Data{1};
    else
        dataMat = S.Data;
    end

    if size(dataMat, 2) >= likelyChannel
        f = dataMat(:, likelyChannel);
    elseif ~isempty(backupChannel) && size(dataMat, 2) >= backupChannel(1)
        f = dataMat(:, backupChannel(1));
    else
        error('extractDerbyForce:ChannelNotFound', ...
            'Data has %d columns; channel %d is out of range.', ...
            size(dataMat, 2), likelyChannel);
    end
elseif isfield(S, 'FORCE')
    f = S.FORCE(:);
else
    error('extractDerbyForce:MissingField', 'Neither Data nor FORCE field exists.');
end
end