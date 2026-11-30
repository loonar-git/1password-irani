using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using System.Threading.Tasks;

namespace _1PasswordTeste
{
    class Program
    {
        static void Main(string[] args)
        {
            var token = Environment.GetEnvironmentVariable("ERP_API_TOKEN")
                        ?? throw new InvalidOperationException("ERP_API_TOKEN não definido");
            Console.WriteLine($"ERP_API_TOKEN: {token}");

            var usuario = Environment.GetEnvironmentVariable("POC_USUARIO")
              ?? throw new InvalidOperationException("POC_USUARIO ausente");
            Console.WriteLine($"POC_USUARIO: {usuario}");

            var senha = Environment.GetEnvironmentVariable("POC_SENHA")
                ?? throw new InvalidOperationException("POC_SENHA ausente");
            Console.WriteLine($"POC_SENHA: {senha}");

        }
    }
}
