@{
  RootModule        = 'Sandbox.psm1'
  ModuleVersion     = '0.1.0'
  GUID              = 'b1d6f3a2-4c8e-4e2a-9d3b-7f5a2c1e0a44'
  Author            = 'niwamo'
  Description       = 'A thin, manifest-driven wrapper around docker for launching dev containers.'
  PowerShellVersion = '5.1'
  FunctionsToExport = @('Invoke-Sandbox')
  CmdletsToExport   = @()
  VariablesToExport = @()
  AliasesToExport   = @('sb')
  PrivateData       = @{
    PSData = @{
      Tags = @('docker', 'devcontainer', 'cli')
    }
  }
}
